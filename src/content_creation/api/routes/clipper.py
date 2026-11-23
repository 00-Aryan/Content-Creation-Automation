"""FastAPI router for Clipper Foundation endpoints (Lane 9 / API).

Provides intake, scoring, ranking, rendering, and download capabilities for
short-form video clipping, backed by an in-memory job registry.
"""

import json
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, JSONResponse

from content_creation.api.schemas import (
    ClipCutRangeResponse,
    ClipperClipItemResponse,
    ClipperJobCreateRequest,
    ClipperJobResponse,
    ClipperRenderRequest,
    ClipperRenderResponse,
)
from content_creation.clipper import (
    ClipScoringPipeline,
    IntakeError,
    LocalFFmpegRenderer,
    MediaIntakeService,
    RenderArtifact,
    RenderError,
    ScoredClipResult,
)
from content_creation.contracts.agency import EvaluationWeightsContract
from content_creation.contracts.clipper import (
    ClipLayoutPreset,
    FacecamCorner,
    VideoSourceContract,
)

router = APIRouter()

WORKSPACE_ROOT = Path(tempfile.gettempdir()) / "content_creation_clipper"
WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)


@dataclass
class ClipperJobState:
    """In-memory state container for an ingested clipper job."""

    job_id: str
    status: str
    source: VideoSourceContract
    clips: List[ScoredClipResult]
    renders: Dict[str, RenderArtifact] = field(default_factory=dict)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    error: Optional[str] = None


# Global in-memory job registry
CLIPPER_JOBS: Dict[str, ClipperJobState] = {}


def get_intake_service() -> MediaIntakeService:
    """Dependency provider for MediaIntakeService."""
    return MediaIntakeService()


def get_scoring_pipeline() -> ClipScoringPipeline:
    """Dependency provider for ClipScoringPipeline."""
    return ClipScoringPipeline()


def get_renderer() -> LocalFFmpegRenderer:
    """Dependency provider for LocalFFmpegRenderer."""
    return LocalFFmpegRenderer()


def _format_job_response(job: ClipperJobState) -> ClipperJobResponse:
    """Convert a ClipperJobState into a ClipperJobResponse."""
    clip_items: List[ClipperClipItemResponse] = []
    for sc in job.clips:
        cid = sc.edl.clip_id
        is_rendered = cid in job.renders
        render_status = "ready" if is_rendered else "not_rendered"
        download_url = (
            f"/clipper/jobs/{job.job_id}/clips/{cid}/download?format=mp4"
            if is_rendered
            else None
        )

        cuts_response = [
            ClipCutRangeResponse(
                start_second=c.start_second,
                end_second=c.end_second,
                spoken_text=c.spoken_text,
                overlay_text=c.overlay_text,
            )
            for c in sc.edl.cuts
        ]

        clip_items.append(
            ClipperClipItemResponse(
                clip_id=cid,
                title=sc.edl.title,
                publish_confidence=sc.edl.publish_confidence,
                total_duration_seconds=sc.edl.total_duration_seconds,
                layout_preset=sc.edl.layout_preset,
                facecam_corner=sc.edl.facecam_corner,
                hook_reason=sc.edl.hook_reason,
                cuts=cuts_response,
                critique=sc.critique,
                used_fallback=sc.used_fallback,
                render_status=render_status,
                download_url=download_url,
            )
        )

    return ClipperJobResponse(
        job_id=job.job_id,
        status=job.status,
        source_title=job.source.title,
        source_duration_seconds=job.source.duration_seconds,
        clips=clip_items,
        created_at=job.created_at,
    )


@router.post(
    "/jobs",
    response_model=ClipperJobResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new video clipping and moment scoring job",
)
def create_clipper_job(
    payload: ClipperJobCreateRequest,
    intake_service: MediaIntakeService = Depends(get_intake_service),
    pipeline: ClipScoringPipeline = Depends(get_scoring_pipeline),
) -> ClipperJobResponse:
    """Ingest a YouTube URL or local video, score candidate moments, and return ranked clips."""
    if not payload.youtube_url and not payload.local_video_path:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Either 'youtube_url' or 'local_video_path' must be provided.",
        )

    weights: Optional[EvaluationWeightsContract] = None
    if payload.weights is not None:
        if isinstance(payload.weights, dict):
            weights = EvaluationWeightsContract(**payload.weights)
        else:
            weights = payload.weights

    try:
        if payload.youtube_url:
            source = intake_service.ingest_youtube_url(
                url=payload.youtube_url,
                workspace_dir=WORKSPACE_ROOT,
            )
        else:
            v_path = Path(payload.local_video_path)  # type: ignore[arg-type]
            sub_path = Path(payload.subtitle_path) if payload.subtitle_path else None
            source = intake_service.ingest_local_video(
                video_path=v_path,
                subtitle_path=sub_path,
                workspace_dir=WORKSPACE_ROOT,
            )
    except IntakeError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Video intake failed: {e}",
        ) from e

    # Run scoring pipeline
    clips = pipeline.generate_ranked_clips(
        source=source,
        top_k=payload.top_k,
        weights=weights,
        layout_preset=payload.layout_preset,
        facecam_corner=payload.facecam_corner,
    )

    job_state = ClipperJobState(
        job_id=source.job_id,
        status="completed",
        source=source,
        clips=clips,
    )
    CLIPPER_JOBS[source.job_id] = job_state
    return _format_job_response(job_state)


@router.get(
    "/jobs/{job_id}",
    response_model=ClipperJobResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve full details and ranked clips of a clipper job",
)
def get_clipper_job(job_id: str) -> ClipperJobResponse:
    """Retrieve full details of a previously submitted clipper job."""
    job = CLIPPER_JOBS.get(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Clipper job '{job_id}' not found.",
        )
    return _format_job_response(job)


@router.post(
    "/jobs/{job_id}/clips/{clip_id}/render",
    response_model=ClipperRenderResponse,
    status_code=status.HTTP_200_OK,
    summary="Render a specific short-form clip using FFmpeg",
)
def render_clip(
    job_id: str,
    clip_id: str,
    payload: ClipperRenderRequest = ClipperRenderRequest(),
    renderer: LocalFFmpegRenderer = Depends(get_renderer),
) -> ClipperRenderResponse:
    """Render a shortlisted clip to 9:16 MP4 using FFmpeg and optionally burn captions."""
    job = CLIPPER_JOBS.get(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Clipper job '{job_id}' not found.",
        )

    target_clip = next((c for c in job.clips if c.edl.clip_id == clip_id), None)
    if not target_clip:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Clip '{clip_id}' not found in job '{job_id}'.",
        )

    layout = payload.layout_preset or target_clip.edl.layout_preset
    corner = payload.facecam_corner or target_clip.edl.facecam_corner
    burn = payload.burn_captions

    try:
        artifact = renderer.render_clip(
            edl=target_clip.edl,
            source_video_path=Path(job.source.local_video_path),
            workspace_dir=WORKSPACE_ROOT / job_id,
            layout_preset=layout,
            facecam_corner=corner,
            burn_captions=burn,
        )
        job.renders[clip_id] = artifact
    except RenderError as e:
        err_msg = str(e)
        if "not found on system path" in err_msg.lower():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"FFmpeg is unavailable: {err_msg}",
            ) from e
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Rendering clip failed: {err_msg}",
        ) from e

    download_url = f"/clipper/jobs/{job_id}/clips/{clip_id}/download?format=mp4"
    return ClipperRenderResponse(
        job_id=job_id,
        clip_id=clip_id,
        status="rendered",
        layout_preset=layout,
        download_url=download_url,
        duration_seconds=artifact.duration_seconds,
    )


@router.get(
    "/jobs/{job_id}/clips/{clip_id}/download",
    summary="Download a rendered clip MP4 or its EDL JSON definition",
)
def download_clip(
    job_id: str,
    clip_id: str,
    format: Literal["mp4", "edl_json"] = Query(
        default="mp4", description="Output format"
    ),
) -> Any:
    """Download a rendered clip MP4 file or retrieve its raw EDL JSON definition."""
    job = CLIPPER_JOBS.get(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Clipper job '{job_id}' not found.",
        )

    target_clip = next((c for c in job.clips if c.edl.clip_id == clip_id), None)
    if not target_clip:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Clip '{clip_id}' not found in job '{job_id}'.",
        )

    if format == "edl_json":
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "clip_id": clip_id,
                "job_id": job_id,
                "edl": target_clip.edl.model_dump(),
                "critique": target_clip.critique.model_dump(),
                "window": target_clip.window.model_dump(),
            },
        )

    # format == "mp4"
    artifact = job.renders.get(clip_id)
    if not artifact:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Clip '{clip_id}' has not been rendered yet. Call POST /clipper/jobs/{job_id}/clips/{clip_id}/render first.",
        )

    if not artifact.output_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rendered video file not found on disk.",
        )

    return FileResponse(
        path=str(artifact.output_path),
        media_type="video/mp4",
        filename=f"{clip_id}.mp4",
    )
