"""Script generation and quality evaluation routes."""

import logging
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import JSONResponse

from content_creation.api.dependencies import get_service_client
from content_creation.api.schemas import (
    EvidenceSourceItem,
    QualityGateSummary,
    RunTelemetrySummary,
    ScriptEvaluateRequest,
    ScriptEvaluateResponse,
    ScriptGenerateRequest,
    ScriptGenerateResponse,
    StageTelemetryItem,
)
from content_creation.contracts.agency import (
    DirectorStoryboardContract,
    EvaluationWeightsContract,
)
from content_creation.evaluation.script_evaluator import (
    evaluate_deterministic_quality_gate,
    evaluate_script,
)
from content_creation.inference.models import (
    ProviderInvalidResponseError,
    ProviderQuotaError,
    ProviderUnavailableError,
)
from content_creation.inference.token_budget import (
    TokenBudgetExceededError,
    TokenBudgetGuard,
)
from content_creation.ui.services.client import ServiceClient

logger = logging.getLogger("content_creation.api.scripts")
router = APIRouter()


def _build_quality_gate_summary(metrics: Any) -> QualityGateSummary:
    """Map evaluation metrics to clean plain-language QualityGateSummary."""
    duration = getattr(metrics, "estimated_speaking_seconds", 0.0)
    words = getattr(metrics, "word_count", 0)
    pacing_status = "Good"
    if duration > 60.0 or words > 180:
        pacing_status = "Too Long"
    elif duration < 20.0 or words < 30:
        pacing_status = "Too Short"

    cliches = getattr(metrics, "banned_cliches_found", []) or []
    invalid_cits = getattr(metrics, "invalid_evidence_citations", []) or []
    has_cta = getattr(metrics, "has_forbidden_carousel_cta", False)
    failures = getattr(metrics, "deterministic_gate_failures", []) or []
    passed = getattr(metrics, "passed_deterministic_gate", True)

    return QualityGateSummary(
        passed=passed,
        cliche_warnings=cliches,
        invalid_citations=invalid_cits,
        duration_seconds=duration,
        word_count=words,
        pacing_status=pacing_status,
        has_forbidden_cta=has_cta,
        failure_reasons=failures,
    )


def _extract_evidence_sources(bundle: Any) -> List[EvidenceSourceItem]:
    """Extract compact EvidenceSourceItem list from an attached EvidenceBundle."""
    if not bundle or not hasattr(bundle, "items"):
        return []
    items: List[EvidenceSourceItem] = []
    for item in bundle.items:
        items.append(
            EvidenceSourceItem(
                evidence_id=getattr(item, "evidence_id", ""),
                title=getattr(item, "title", None),
                url=getattr(item, "url", None),
                angle_tag=getattr(item, "angle_tag", "primary_source"),
                snippet=getattr(item, "snippet", ""),
            )
        )
    return items


def _load_model_rates() -> Dict[str, tuple[float, float]]:
    """Load per-1k prompt/completion USD rates from config/models.yaml."""
    try:
        from content_creation.inference.models_config import load_models_config

        cfg = load_models_config()
        rates: Dict[str, tuple[float, float]] = {}
        for tier_cfg in cfg.tiers.values():
            rates[tier_cfg.primary_model] = (
                float(tier_cfg.cost_per_1k_prompt_usd),
                float(tier_cfg.cost_per_1k_completion_usd),
            )
        return rates
    except Exception:
        return {}


def _estimate_stage_cost_usd(
    stage: StageTelemetryItem,
    model_rates: Dict[str, tuple[float, float]],
) -> tuple[float, bool]:
    """Calculate stage USD cost from config/models.yaml rates.

    Returns:
        (cost_usd, cost_known): cost_known is False when the model is not listed
        in config/models.yaml so we never fabricate an arbitrary price.
    """
    if stage.cached or stage.provider in (
        "deterministic",
        "offline",
        "local",
        "unknown",
    ):
        return 0.0, True
    model_lower = stage.model.lower()
    if ":free" in model_lower:
        return 0.0, True
    if stage.model in model_rates:
        prompt_rate, comp_rate = model_rates[stage.model]
        cost = (
            stage.prompt_tokens / 1000.0 * prompt_rate
            + stage.completion_tokens / 1000.0 * comp_rate
        )
        return cost, True
    return 0.0, False


def _build_run_telemetry(
    result: Any,
    topic_budget: int,
    research_status: str,
    has_critique: bool,
) -> RunTelemetrySummary:
    """Build structured RunTelemetrySummary from TimedServiceResult metadata."""
    raw_tel = getattr(result, "telemetry", None) or {}
    raw_stages = raw_tel.get("stages") or []

    stages: List[StageTelemetryItem] = []
    research_dur = float(raw_tel.get("research_duration_seconds", 0.0) or 0.0)
    if research_status == "attached" or research_dur > 0.0:
        stages.append(
            StageTelemetryItem(
                role="research",
                model="arxiv / search" if research_status == "attached" else "skipped",
                provider="local",
                duration_seconds=round(research_dur, 3),
            )
        )

    for s in raw_stages:
        stages.append(StageTelemetryItem(**s))

    if getattr(result, "used_fallback", False) and not raw_stages:
        stages.append(
            StageTelemetryItem(
                role="deterministic_fallback",
                model="template-engine",
                provider="deterministic",
                duration_seconds=round(
                    float(getattr(result, "duration_seconds", 0.0) or 0.0), 3
                ),
            )
        )

    total_prompt = sum(s.prompt_tokens for s in stages)
    total_completion = sum(s.completion_tokens for s in stages)
    total_tokens = sum(s.total_tokens for s in stages)

    model_rates = _load_model_rates()
    stage_costs = [_estimate_stage_cost_usd(s, model_rates) for s in stages]
    cost_known = all(known for _, known in stage_costs)
    est_cost = round(sum(cost for cost, _ in stage_costs), 6) if cost_known else 0.0
    any_estimated = any(s.tokens_estimated for s in stages)
    total_dur = float(
        raw_tel.get("total_duration_seconds")
        or getattr(result, "duration_seconds", 0.0)
        or 0.0
    )

    tools_used: List[str] = []
    if research_status == "attached":
        tools_used.append("Evidence research")
    tools_used.append("Teachability & format routing")
    if getattr(result, "used_fallback", False):
        tools_used.append("Deterministic fallback engine")
    else:
        tools_used.append("Tiered LLM chain")
    if has_critique:
        tools_used.append("Strategist critique & verifier")
    tools_used.append("Deterministic quality gate")

    return RunTelemetrySummary(
        total_prompt_tokens=total_prompt,
        total_completion_tokens=total_completion,
        total_tokens=total_tokens,
        topic_token_budget=topic_budget,
        est_cost_usd=est_cost,
        cost_known=cost_known,
        total_duration_seconds=round(total_dur, 3),
        tokens_estimated=any_estimated,
        stages=stages,
        tools_used=tools_used,
    )


@router.post(
    "/generate",
    response_model=ScriptGenerateResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute Strategist -> Writer -> Director video script chain",
)
def generate_script(
    req: ScriptGenerateRequest,
    client: ServiceClient = Depends(get_service_client),
) -> ScriptGenerateResponse:
    """Run educational video script creative chain with strict carousel CTA sanitization."""
    topic_id = req.topic_id.strip()
    if not topic_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="topic_id is required",
        )

    plugin_id = req.plugin_id.strip() if req.plugin_id else "ai_engineering"
    if plugin_id == "gaming_esports" and req.gaming_inputs is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="gaming_inputs is required when plugin_id is 'gaming_esports'",
        )

    from content_creation.tracks.education.domain_plugins import DomainPluginRegistry

    registry = DomainPluginRegistry()
    try:
        registry.get(plugin_id)
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid plugin_id '{plugin_id}': {exc}",
        )

    weights_contract = None
    if req.weights:
        try:
            if isinstance(req.weights, EvaluationWeightsContract):
                weights_contract = req.weights
            elif isinstance(req.weights, dict):
                weights_contract = EvaluationWeightsContract(**req.weights)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid weights: {exc}",
            )

    # Check TokenBudgetGuard ceiling before generation/refinement
    guard = TokenBudgetGuard()
    try:
        guard.check_budget(
            run_id=f"run_{topic_id}",
            topic_id=topic_id,
            stage="script_generation",
            est_prompt_tokens=400,
        )
    except TokenBudgetExceededError as ex:
        logger.warning("Token budget exceeded for topic %s: %s", topic_id, ex)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily/topic token limit reached for this run — you can still edit manually or finalize.",
        )

    # Load attached research evidence bundle if available or auto-bind
    bundle, research_status = client.ensure_evidence_bundle(
        topic_id=topic_id,
        plugin_id=plugin_id,
        max_sources=3,
    )
    evidence_sources = _extract_evidence_sources(bundle)

    operator_instruction = req.instruction
    if req.instruction and (req.current_script or req.current_hook):
        if req.current_script:
            operator_instruction = (
                f"{req.instruction.strip()}\n\n"
                f"[Refining current draft]\n"
                f"Current Hook: {req.current_hook or ''}\n"
                f"Current Script: {req.current_script.strip()}"
            )
        else:
            operator_instruction = req.instruction.strip()

    try:
        result = client.execute_creative_chain(
            topic_id=topic_id,
            plugin_id=plugin_id,
            weights=weights_contract,
            operator_instruction=operator_instruction,
            gaming_inputs=req.gaming_inputs,
        )
    except ProviderQuotaError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)
        )
    except ProviderUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        )
    except ProviderInvalidResponseError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    except (KeyError, ValueError) as exc:
        logger.warning(
            "Script generation validation failed for topic %s: %s", topic_id, exc
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Script generation failed: {exc}",
        )
    except Exception as exc:
        logger.warning("Script generation failed for topic %s: %s", topic_id, exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Script generation failed: {exc}",
        )

    chain_res = result.result
    if isinstance(chain_res, tuple) and len(chain_res) == 3:
        _, writer, director = chain_res
    else:
        writer = getattr(chain_res, "writer", chain_res)
        director = getattr(chain_res, "director", chain_res)

    storyboard = getattr(result, "storyboard", None)
    if plugin_id != "gaming_esports" and getattr(director, "visual_hook_overlay", ""):
        opening_visual_hook = director.visual_hook_overlay
    elif storyboard is not None and getattr(storyboard, "opening_visual_hook", None):
        opening_visual_hook = storyboard.opening_visual_hook
    else:
        opening_visual_hook = getattr(
            director,
            "visual_hook_overlay",
            getattr(director, "opening_visual_hook", ""),
        )

    chain_research_status = getattr(result, "research_status", research_status)
    if not evidence_sources:
        bundle = client.ctx.storage.get_evidence_bundle(topic_id)
        if bundle and bundle.items:
            evidence_sources = _extract_evidence_sources(bundle)
            chain_research_status = "attached"

    full_script = getattr(writer, "full_script", "")
    cta_text = getattr(writer, "call_to_action", "")
    qg_metrics = evaluate_deterministic_quality_gate(
        script_text=full_script,
        cta_text=cta_text,
        evidence_bundle=bundle,
    )

    revision_count = getattr(result, "revision_count", 0)
    if (req.current_script or req.current_hook) and revision_count == 0:
        revision_count = 1

    critique_obj = getattr(result, "critique", None)
    publish_conf: Optional[float] = None
    tot_loss: Optional[float] = None
    eff_score: Optional[float] = None
    pen_breakdown: Optional[Dict[str, float]] = None

    if critique_obj is not None:
        if isinstance(critique_obj, dict):
            publish_conf = critique_obj.get("publish_confidence")
            tot_loss = critique_obj.get("total_loss")
            eff_score = critique_obj.get("effective_score")
            pen_breakdown = critique_obj.get("penalty_breakdown")
        else:
            publish_conf = getattr(critique_obj, "publish_confidence", None)
            tot_loss = getattr(critique_obj, "total_loss", None)
            eff_score = getattr(critique_obj, "effective_score", None)
            pen_breakdown = getattr(critique_obj, "penalty_breakdown", None)

    client.save_script_run(
        topic_id=topic_id,
        storyboard=storyboard,
        critique=critique_obj,
        plugin_id=result.plugin_id or plugin_id,
        gaming_inputs=req.gaming_inputs,
        script_text=full_script,
        hook=writer.hook_spoken,
        cta=cta_text,
    )

    telemetry = _build_run_telemetry(
        result=result,
        topic_budget=guard.max_tokens_per_topic,
        research_status=chain_research_status,
        has_critique=critique_obj is not None,
    )

    return ScriptGenerateResponse(
        topic_id=topic_id,
        hook=writer.hook_spoken,
        script_text=full_script,
        cta=cta_text,
        estimated_duration_sec=writer.estimated_duration_sec,
        opening_visual_hook=opening_visual_hook,
        scenes_count=len(director.scenes),
        word_count=writer.word_count,
        elapsed_seconds=result.duration_seconds,
        evidence_sources=evidence_sources,
        quality_gate=_build_quality_gate_summary(qg_metrics),
        used_fallback=result.used_fallback,
        fallback_reason=result.fallback_reason,
        plugin_id=result.plugin_id,
        research_status=chain_research_status,
        critique=critique_obj,
        revision_count=revision_count,
        storyboard=storyboard,
        publish_confidence=publish_conf,
        total_loss=tot_loss,
        effective_score=eff_score,
        penalty_breakdown=pen_breakdown,
        telemetry=telemetry,
    )


@router.post(
    "/evaluate",
    response_model=ScriptEvaluateResponse,
    status_code=status.HTTP_200_OK,
    summary="Evaluate script quality, speaking pace, forbidden CTA, and source groundedness",
)
def evaluate_script_route(
    req: ScriptEvaluateRequest,
    client: ServiceClient = Depends(get_service_client),
) -> ScriptEvaluateResponse:
    """Run deterministic script metrics and optional on-demand LLM faithfulness evaluation."""
    bundle = None
    if req.topic_id:
        bundle = client.ctx.storage.get_evidence_bundle(req.topic_id.strip())

    evidence_sources = _extract_evidence_sources(bundle)

    if req.topic_id and not req.script_text:
        try:
            metrics = client.evaluate_script(
                topic_id=req.topic_id.strip(),
                on_demand_llm=req.use_llm,
            )
        except ProviderQuotaError as exc:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)
            )
        except Exception as exc:
            logger.warning(
                "Script evaluation failed for topic %s: %s", req.topic_id, exc
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Script evaluation failed: {exc}",
            )
        if metrics is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No script found for topic '{req.topic_id}'",
            )
    else:
        if not req.script_text:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Either topic_id or script_text must be provided",
            )
        try:
            metrics = evaluate_script(
                script_text=req.script_text,
                source_text=req.source_text or "",
                cta_text=req.cta_text,
                claims=req.claims,
                evidence_bundle=bundle,
                on_demand_llm=req.use_llm,
            )
        except ProviderQuotaError as exc:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)
            )
        except Exception as exc:
            logger.warning("Script evaluation failed: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Script evaluation failed: {exc}",
            )

    qg_summary = _build_quality_gate_summary(metrics)

    return ScriptEvaluateResponse(
        word_count=metrics.word_count,
        estimated_speaking_seconds=metrics.estimated_speaking_seconds,
        opening_sentence_length_words=metrics.opening_sentence_length_words,
        average_sentence_length_words=metrics.average_sentence_length_words,
        has_forbidden_carousel_cta=metrics.has_forbidden_carousel_cta,
        forbidden_cta_matches=metrics.forbidden_cta_matches,
        overlap_score=metrics.overlap_score,
        claims_supported_ratio=metrics.claims_supported_ratio,
        groundedness_passed=metrics.groundedness_passed,
        latency_ms=metrics.latency_ms,
        llm_faithfulness_score=metrics.llm_faithfulness_score,
        llm_faithfulness_rationale=metrics.llm_faithfulness_rationale,
        has_banned_cliches=getattr(metrics, "has_banned_cliches", False),
        banned_cliches_found=getattr(metrics, "banned_cliches_found", []),
        has_invalid_citations=getattr(metrics, "has_invalid_citations", False),
        invalid_evidence_citations=getattr(metrics, "invalid_evidence_citations", []),
        valid_evidence_citations=getattr(metrics, "valid_evidence_citations", []),
        passed_deterministic_gate=getattr(metrics, "passed_deterministic_gate", True),
        deterministic_gate_failures=getattr(metrics, "deterministic_gate_failures", []),
        evidence_sources=evidence_sources,
        quality_gate=qg_summary,
    )


def format_shot_sheet_markdown(storyboard: Any) -> str:
    """Formats a DirectorStoryboardContract into a downloadable Markdown Shot Sheet table."""
    lines = [
        "| Time | Beat | Spoken Line | Clip Cue | Overlay | Pacing | Source Ref |",
        "|---|---|---|---|---|---|---|",
    ]
    cues = getattr(storyboard, "cues", []) or []
    for cue in cues:
        start = getattr(cue, "start_second", 0.0)
        end = getattr(cue, "end_second", 0.0)
        time_str = f"{start:.1f}s - {end:.1f}s"
        beat_idx = str(getattr(cue, "beat_index", ""))
        spoken = (
            (getattr(cue, "spoken_line", "") or "")
            .replace("|", "\\|")
            .replace("\n", " ")
        )
        clip_cue = (
            (getattr(cue, "visual_description", "") or "")
            .replace("|", "\\|")
            .replace("\n", " ")
        )
        overlay = (
            (getattr(cue, "on_screen_text", "") or "-")
            .replace("|", "\\|")
            .replace("\n", " ")
        )
        pacing = getattr(cue, "pacing_cue", "normal")
        source_ref = getattr(cue, "source_clip_ref", None) or "-"
        lines.append(
            f"| {time_str} | {beat_idx} | {spoken} | {clip_cue} | {overlay} | {pacing} | {source_ref} |"
        )
    return "\n".join(lines)


def format_edl_json(
    topic_id: str,
    plugin_id: str,
    storyboard: Any,
    critique: Optional[Any] = None,
) -> dict[str, Any]:
    """Formats storyboard cues into an EDL JSON structure."""
    beats = []
    cues = getattr(storyboard, "cues", []) or []
    for cue in cues:
        beats.append(
            {
                "beat_index": getattr(cue, "beat_index", 0),
                "start_second": getattr(cue, "start_second", 0.0),
                "end_second": getattr(cue, "end_second", 0.0),
                "spoken_line": getattr(cue, "spoken_line", ""),
                "visual_type": getattr(cue, "visual_type", ""),
                "visual_description": getattr(cue, "visual_description", ""),
                "on_screen_text": getattr(cue, "on_screen_text", ""),
                "pacing_cue": getattr(cue, "pacing_cue", "normal"),
                "source_clip_ref": getattr(cue, "source_clip_ref", None),
            }
        )

    critique_summary = None
    if critique is not None:
        if hasattr(critique, "model_dump"):
            critique_summary = critique.model_dump()
        elif isinstance(critique, dict):
            critique_summary = critique

    return {
        "topic_id": topic_id,
        "plugin_id": plugin_id,
        "critique": critique_summary,
        "beats": beats,
    }


@router.get(
    "/{topic_id}/export",
    summary="Export generated script beat sheet as Markdown Shot Sheet or EDL JSON",
)
def export_script(
    topic_id: str,
    format: Literal["shot_sheet_md", "edl_json"] = "shot_sheet_md",
    client: ServiceClient = Depends(get_service_client),
):
    """Export generated script beat sheet as Markdown Shot Sheet table or EDL JSON."""
    clean_id = topic_id.strip()
    run_data = client.get_script_run(clean_id)
    if not run_data or run_data.get("storyboard") is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No generated storyboard found for topic '{clean_id}'",
        )

    storyboard = run_data["storyboard"]
    plugin_id = run_data.get("plugin_id") or "ai_engineering"
    critique = run_data.get("critique")

    if format == "shot_sheet_md":
        md_text = format_shot_sheet_markdown(storyboard)
        return Response(content=md_text, media_type="text/markdown")
    elif format == "edl_json":
        payload = format_edl_json(clean_id, plugin_id, storyboard, critique)
        return JSONResponse(content=payload, media_type="application/json")
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported format '{format}'. Supported formats: 'shot_sheet_md', 'edl_json'",
        )
