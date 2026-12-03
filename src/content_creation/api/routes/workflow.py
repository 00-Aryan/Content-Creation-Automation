"""Workflow management routes executing Stages 3-7 LangGraph."""

import logging
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from content_creation.api.dependencies import get_service_client
from content_creation.api.schemas import (
    WorkflowResumeRequest,
    WorkflowResumeResponse,
    WorkflowRunRequest,
    WorkflowRunResponse,
    WorkflowStateResponse,
)
from content_creation.ui.services.client import ServiceClient

logger = logging.getLogger("content_creation.api.workflow")
router = APIRouter()


@router.post(
    "/run",
    response_model=WorkflowRunResponse,
    status_code=status.HTTP_200_OK,
    summary="Start or advance Stages 3-7 LangGraph for a topic",
)
def run_workflow(
    req: WorkflowRunRequest,
    client: ServiceClient = Depends(get_service_client),
) -> WorkflowRunResponse:
    """Run Stages 3-7 LangGraph synthesis and progress to the first interrupt gate."""
    topic_id = req.topic_id.strip()
    if not topic_id and req.thread_id:
        topic_id = (
            req.thread_id[6:] if req.thread_id.startswith("topic_") else req.thread_id
        )
    if not topic_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="topic_id is required",
        )

    thread_id = req.thread_id or f"topic_{topic_id}"
    formats = req.active_formats or ["short_video"]

    try:
        result = client.run_production_graph(
            topic_id=topic_id,
            active_formats=formats,
            checkpoint_db=req.checkpoint_db,
        )
    except Exception as exc:
        logger.warning("Workflow execution failed for topic %s: %s", topic_id, exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Workflow run failed: {exc}",
        )

    output = result.result or {}
    interrupted = "__interrupt__" in output
    pending_interrupt: Optional[Dict[str, Any]] = None
    if interrupted and output.get("__interrupt__"):
        first_int = output["__interrupt__"][0]
        pending_interrupt = getattr(first_int, "value", first_int)

    return WorkflowRunResponse(
        topic_id=topic_id,
        thread_id=thread_id,
        interrupted=interrupted,
        current_stage=str(output.get("current_stage", "unknown")),
        pending_interrupt=pending_interrupt,
        manifest_ready=bool(output.get("manifest_ready", False)),
        generated_assets_count=len(output.get("generated_assets", [])),
        active_formats=output.get("active_formats", formats),
        elapsed_seconds=result.duration_seconds,
    )


@router.get(
    "/state/{thread_id}",
    response_model=WorkflowStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Inspect durable checkpointed state and interrupt status of a thread",
)
def get_workflow_state(
    thread_id: str,
    client: ServiceClient = Depends(get_service_client),
) -> WorkflowStateResponse:
    """Fetch current stage, pending interrupt payload, and manifest readiness from checkpointer."""
    from content_creation.workflow.graph.builder import build_production_graph
    from content_creation.workflow.graph.checkpointer import create_sqlite_saver

    base_dir = getattr(client.ctx, "base_dir", Path("."))
    db_path = base_dir / "data" / "langgraph_checkpoints.sqlite"
    saver = create_sqlite_saver(db_path)
    graph = build_production_graph(checkpointer=saver)

    normalized_thread = thread_id.strip()
    cfg = {"configurable": {"thread_id": normalized_thread}}
    snapshot = graph.get_state(cfg)

    # Check alternate thread_id formatting if not found initially
    if not snapshot or not snapshot.values:
        alt_thread = (
            normalized_thread[6:]
            if normalized_thread.startswith("topic_")
            else f"topic_{normalized_thread}"
        )
        alt_snapshot = graph.get_state({"configurable": {"thread_id": alt_thread}})
        if alt_snapshot and alt_snapshot.values:
            snapshot = alt_snapshot
            normalized_thread = alt_thread
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No workflow checkpoint found for thread_id '{thread_id}'",
            )

    values = snapshot.values or {}
    topic_id = values.get("topic_id")
    if not topic_id and normalized_thread.startswith("topic_"):
        topic_id = normalized_thread[6:]

    pending_interrupt: Optional[Dict[str, Any]] = None
    if snapshot.tasks:
        for task in snapshot.tasks:
            if getattr(task, "interrupts", None):
                first_int = task.interrupts[0]
                pending_interrupt = getattr(first_int, "value", first_int)
                break

    is_interrupted = pending_interrupt is not None or bool(snapshot.next)
    generated_assets = values.get("generated_assets", [])
    asset_types = [
        a.get("format_type")
        for a in generated_assets
        if isinstance(a, dict) and "format_type" in a
    ]

    return WorkflowStateResponse(
        thread_id=normalized_thread,
        topic_id=topic_id,
        current_stage=str(values.get("current_stage", "in_progress")),
        is_interrupted=is_interrupted,
        pending_interrupt=pending_interrupt,
        manifest_ready=bool(values.get("manifest_ready", False)),
        review_verdict=values.get("stage7_verdict"),
        revision_count=int(values.get("revision_count", 0)),
        active_formats=values.get("active_formats", []),
        generated_asset_types=asset_types,
    )


@router.post(
    "/resume",
    response_model=WorkflowResumeResponse,
    status_code=status.HTTP_200_OK,
    summary="Resume an interrupted LangGraph gate via Command(resume=...)",
)
def resume_workflow(
    req: WorkflowResumeRequest,
    client: ServiceClient = Depends(get_service_client),
) -> WorkflowResumeResponse:
    """Resume an interrupted gate with decision payload while preserving ReviewHistoryEntry immutability."""
    topic_id = req.topic_id
    if not topic_id and req.thread_id:
        topic_id = (
            req.thread_id[6:] if req.thread_id.startswith("topic_") else req.thread_id
        )
    if not topic_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either topic_id or thread_id must be provided to resume workflow",
        )

    thread_id = req.thread_id or f"topic_{topic_id}"
    decision = dict(req.decision)
    if req.feedback:
        decision["feedback"] = req.feedback
        decision["notes"] = req.feedback
    if req.active_formats:
        decision["active_formats"] = req.active_formats

    try:
        result = client.resume_production_graph(
            topic_id=topic_id,
            decision=decision,
            checkpoint_db=req.checkpoint_db,
        )
    except Exception as exc:
        logger.warning("Workflow resume failed for topic %s: %s", topic_id, exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Workflow resume failed: {exc}",
        )

    output = result.result or {}
    interrupted = "__interrupt__" in output
    pending_interrupt: Optional[Dict[str, Any]] = None
    if interrupted and output.get("__interrupt__"):
        first_int = output["__interrupt__"][0]
        pending_interrupt = getattr(first_int, "value", first_int)

    return WorkflowResumeResponse(
        topic_id=topic_id,
        thread_id=thread_id,
        interrupted=interrupted,
        current_stage=str(output.get("current_stage", "unknown")),
        pending_interrupt=pending_interrupt,
        manifest_ready=bool(output.get("manifest_ready", False)),
        review_history_count=len(output.get("review_history", [])),
        elapsed_seconds=result.duration_seconds,
    )
