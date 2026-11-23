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

    if req.instruction and (req.current_script or req.current_hook):
        instruction = req.instruction.strip().lower()
        current_script = req.current_script or ""
        current_hook = req.current_hook or ""
        current_cta = req.current_cta or "Drop a comment with REEL for the breakdown."
        current_visual = req.current_visual_hook or ""

        # Attempt LLM refinement if available
        refined = False
        try:
            from content_creation.inference import InferenceManager
            manager = InferenceManager()
            refine_prompt = (
                f"You are an expert short-form video director. Refine this video script according to instruction:\n"
                f"Instruction: {req.instruction}\n\n"
                f"Current Visual Hook: {current_visual}\n"
                f"Current Hook: {current_hook}\n"
                f"Current Script: {current_script}\n"
                f"Current CTA: {current_cta}\n\n"
                f"Respond in valid JSON only with keys: 'hook', 'script_text', 'cta', 'opening_visual_hook'."
            )
            res = manager.generate(prompt=refine_prompt, task_type="generation")
            if res.success and res.text:
                import json
                cleaned = res.text.strip().replace("```json", "").replace("```", "").strip()
                parsed = json.loads(cleaned)
                hook = str(parsed.get("hook", current_hook))
                script_text = str(parsed.get("script_text", current_script))
                cta = str(parsed.get("cta", current_cta))
                opening_visual_hook = str(parsed.get("opening_visual_hook", current_visual))
                refined = True
                # Record usage in ledger
                guard.record_usage(
                    run_id=f"run_{topic_id}",
                    topic_id=topic_id,
                    stage="script_refinement",
                    attempt=1,
                    model=manager._provider.model_name,
                    prompt_tokens=len(refine_prompt.split()) * 2,
                    completion_tokens=len(res.text.split()) * 2,
                    est_cost_usd=0.0005,
                )
        except TokenBudgetExceededError:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Daily/topic token limit reached for this run — you can still edit manually or finalize.",
            )
        except Exception as exc:
            logger.debug("LLM refinement fallback: %s", exc)

        if not refined:
            # Deterministic refinement heuristics
            hook = current_hook
            script_text = current_script
            cta = current_cta
            opening_visual_hook = current_visual

            if any(k in instruction for k in ("punch", "shorter", "fast", "tight", "brief")):
                if hook and not hook.startswith("STOP:"):
                    hook = f"STOP. {hook.replace('If you are learning modern AI architectures like ', 'Almost nobody realizes: ')}"
                if opening_visual_hook and not opening_visual_hook.startswith("STOP:"):
                    opening_visual_hook = f"STOP: {opening_visual_hook[:18].upper()}"
            elif any(k in instruction for k in ("casual", "conversational", "friendly", "simple")):
                hook = f"Here is the unfiltered truth: {hook}"
            elif any(k in instruction for k in ("cta", "call to action")):
                cta = "Save this reel and comment GUIDE for the step-by-step notes."
            else:
                hook = f"Pro Tip: {hook}"

        words = script_text.split()
        qg_metrics = evaluate_deterministic_quality_gate(
            script_text=script_text,
            cta_text=cta,
            evidence_bundle=bundle,
        )

        return ScriptGenerateResponse(
            topic_id=topic_id,
            hook=hook,
            script_text=script_text,
            cta=cta,
            estimated_duration_sec=max(round(len(words) / 2.25), 15),
            opening_visual_hook=opening_visual_hook,
            scenes_count=3,
            word_count=len(words),
            elapsed_seconds=0.1,
            evidence_sources=evidence_sources,
            quality_gate=_build_quality_gate_summary(qg_metrics),
            used_fallback=not refined,
            fallback_reason=None if refined else "offline_no_api_key",
            plugin_id=plugin_id,
            research_status=research_status,
            critique=None,
            revision_count=1 if refined else 0,
        )

    try:
        result = client.execute_creative_chain(
            topic_id=topic_id,
            plugin_id=plugin_id,
            weights=weights_contract,
            operator_instruction=req.instruction,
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
        critique=getattr(result, "critique", None),
        revision_count=getattr(result, "revision_count", 0),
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
