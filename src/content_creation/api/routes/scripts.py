"""Script generation and quality evaluation routes."""

import logging
from typing import Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status

from content_creation.api.dependencies import get_service_client
from content_creation.api.schemas import (
    EvidenceSourceItem,
    QualityGateSummary,
    ScriptEvaluateRequest,
    ScriptEvaluateResponse,
    ScriptGenerateRequest,
    ScriptGenerateResponse,
)
from content_creation.contracts.agency import EvaluationWeightsContract
from content_creation.evaluation.script_evaluator import (
    evaluate_deterministic_quality_gate,
    evaluate_script,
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
        )
    except (KeyError, ValueError) as exc:
        logger.warning("Script generation validation failed for topic %s: %s", topic_id, exc)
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
    if storyboard is not None and getattr(storyboard, "opening_visual_hook", None):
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
        except Exception as exc:
            logger.warning("Script evaluation failed for topic %s: %s", req.topic_id, exc)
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
