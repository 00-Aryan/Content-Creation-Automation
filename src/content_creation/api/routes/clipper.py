"""FastAPI router for Clipper Foundation endpoints (Lane 9 / API).

Provides intake, scoring, ranking, rendering, download, RAG search, and background
processing capabilities for short-form video clipping, backed by an in-memory job registry.
"""

import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Literal, Optional, Union

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Response,
    status,
)
from fastapi.responses import FileResponse, JSONResponse

from content_creation.api.schemas import (
    ClipCutRangeResponse,
    ClipperClipItemResponse,
    ClipperJobCreateRequest,
    ClipperJobResponse,
    ClipperRenderRequest,
    ClipperRenderResponse,
    ClipperSearchRequest,
)
from content_creation.clipper import (
    ClipScoringPipeline,
    HashBagEmbeddingProvider,
    InMemoryVectorIndex,
    IntakeError,
    LocalFFmpegRenderer,
    MediaIntakeService,
    RagScoredClipResult,
    RenderArtifact,
    RenderError,
    ScoredClipResult,
    VideoRagClipPipeline,
    VideoRAGRetriever,
    VideoRAGStore,
)
from content_creation.clipper.batch_intake import compute_batch_windows
from content_creation.clipper.rag_store import ChromaVectorIndex
from content_creation.contracts.agency import EvaluationWeightsContract
from content_creation.contracts.clipper import (
    ClipLayoutPreset,
    FacecamCorner,
    VideoSourceContract,
)
from content_creation.contracts.video_rag import RetrievalQueryContract

router = APIRouter()

WORKSPACE_ROOT = Path(tempfile.gettempdir()) / "content_creation_clipper"
WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Module-level singleton — shared across all requests within one server process
# so that the in-memory + ChromaDB vector index persists between calls.
# ---------------------------------------------------------------------------
_RAG_PIPELINE_SINGLETON: Optional[VideoRagClipPipeline] = None


def _build_rag_pipeline() -> VideoRagClipPipeline:
    db_path = WORKSPACE_ROOT / "video_rag.db"
    chroma_dir = WORKSPACE_ROOT / "chroma_db"
    emb = HashBagEmbeddingProvider()
    store = VideoRAGStore(
        db_path=db_path,
        chroma_dir=chroma_dir,
        embedding_provider=emb,
        vector_backend=ChromaVectorIndex(chroma_dir),
    )
    retriever = VideoRAGRetriever(store=store, embedding_provider=emb)
    return VideoRagClipPipeline(store=store, retriever=retriever)


def get_rag_pipeline() -> VideoRagClipPipeline:
    """Return (and lazily initialise) the module-level RAG pipeline singleton."""
    global _RAG_PIPELINE_SINGLETON
    if _RAG_PIPELINE_SINGLETON is None:
        _RAG_PIPELINE_SINGLETON = _build_rag_pipeline()
    return _RAG_PIPELINE_SINGLETON


@dataclass
class ClipperJobState:
    """In-memory state container for an ingested clipper job."""

    job_id: str
    status: str
    source: Optional[VideoSourceContract]
    clips: List[Union[ScoredClipResult, RagScoredClipResult]]
    renders: Dict[str, RenderArtifact] = field(default_factory=dict)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    stage: str = "completed"
    completed_batches: int = 0
    total_batches: int = 0
    clip_mode: str = "legacy_window"
    error_message: Optional[str] = None
    reaction_summaries: Dict[str, dict] = field(default_factory=dict)
    overlay_guardrails: Dict[str, dict] = field(default_factory=dict)
    # Stored so the background task can record it once download finishes
    _youtube_url: Optional[str] = field(default=None, repr=False)
    _local_video_path: Optional[str] = field(default=None, repr=False)
    _subtitle_path: Optional[str] = field(default=None, repr=False)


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

        reaction_summary: Optional[Dict[str, Optional[Union[float, int]]]] = None
        overlay_guardrail: Optional[Dict[str, Any]] = None
        vid_id: Optional[str] = None

        if isinstance(sc, RagScoredClipResult):
            arc = sc.arc.parent_chunk
            vid_id = arc.video_id
            reaction_summary = {
                "rms_zscore": arc.reaction.audio.rms_zscore,
                "silence_ratio": arc.reaction.audio.silence_ratio,
                "scene_cuts_per_min": arc.reaction.visual.scene_cuts_per_min,
                "youtube_heatmap_peak": arc.reaction.visual.youtube_heatmap_peak,
                "composite_energy_score": arc.reaction.composite_energy_score,
                "rrf_score": sc.arc.rrf_score,
            }
            overlay_guardrail = {
                "numeric_delta_verified": sc.overlay_guardrail.numeric_delta_verified,
                "unverified_numbers": list(sc.overlay_guardrail.unverified_numbers),
                "passed": sc.overlay_guardrail.passed,
            }
        elif cid in job.reaction_summaries:
            reaction_summary = job.reaction_summaries[cid]
            overlay_guardrail = job.overlay_guardrails.get(cid)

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
                reaction_summary=reaction_summary,
                overlay_guardrail=overlay_guardrail,
                video_id=vid_id,
            )
        )

    source_title = job.source.title if job.source else "Unknown"
    source_duration = job.source.duration_seconds if job.source else 0.0

    return ClipperJobResponse(
        job_id=job.job_id,
        status=job.status,
        stage=job.stage,
        completed_batches=job.completed_batches,
        total_batches=job.total_batches,
        error_message=job.error_message,
        clip_mode=job.clip_mode,
        source_title=source_title,
        source_duration_seconds=source_duration,
        clips=clip_items,
        created_at=job.created_at,
    )


def _is_already_indexed(video_id: str, rag_pipeline: VideoRagClipPipeline) -> bool:
    """Return True if any micro-beat chunks exist in the store for this video_id."""
    import sqlite3

    db_path = rag_pipeline.store.db_path
    if not db_path.exists():
        return False
    try:
        conn = sqlite3.connect(str(db_path), timeout=5.0)
        row = conn.execute(
            "SELECT COUNT(*) FROM rag_chunks WHERE video_id = ? AND chunk_level = 'micro_beat' LIMIT 1",
            (video_id,),
        ).fetchone()
        conn.close()
        return bool(row and row[0] > 0)
    except Exception:
        return False


def _execute_background_scoring(
    job_id: str,
    payload: ClipperJobCreateRequest,
    pipeline: ClipScoringPipeline,
    rag_pipeline: VideoRagClipPipeline,
    intake_service: MediaIntakeService,
) -> None:
    """Worker task executed in background thread.

    For youtube_url jobs the yt-dlp download happens here (not in the HTTP handler),
    so POST /clipper/jobs returns 201 immediately with stage='downloading'.
    """
    job_state = CLIPPER_JOBS.get(job_id)
    if not job_state:
        return

    try:
        # ------------------------------------------------------------------
        # Phase 1: resolve VideoSourceContract (may download from YouTube)
        # ------------------------------------------------------------------
        job_state.stage = "downloading"

        if job_state._youtube_url:
            source = intake_service.ingest_youtube_url(
                url=job_state._youtube_url,
                workspace_dir=WORKSPACE_ROOT,
            )
        elif job_state._local_video_path:
            from pathlib import Path as _Path

            v_path = _Path(job_state._local_video_path)
            sub_path = (
                _Path(job_state._subtitle_path) if job_state._subtitle_path else None
            )
            source = intake_service.ingest_local_video(
                video_path=v_path,
                subtitle_path=sub_path,
                workspace_dir=WORKSPACE_ROOT,
            )
        else:
            raise IntakeError("No video source provided to background worker")

        # Store source on the job state so _format_job_response can use it
        job_state.source = source

        # ------------------------------------------------------------------
        # Phase 2: set accurate total_batches now that duration is known
        # ------------------------------------------------------------------
        windows = compute_batch_windows(source.duration_seconds)
        job_state.total_batches = max(1, len(windows))

        # ------------------------------------------------------------------
        # Phase 3: build weights if provided
        # ------------------------------------------------------------------
        weights: Optional[EvaluationWeightsContract] = None
        if payload.weights is not None:
            if isinstance(payload.weights, dict):
                weights = EvaluationWeightsContract(**payload.weights)
            else:
                weights = payload.weights

        # ------------------------------------------------------------------
        # Phase 4: ingest or search
        # ------------------------------------------------------------------
        if payload.clip_mode == "rag_hybrid":
            already_indexed = _is_already_indexed(source.job_id, rag_pipeline)

            if not already_indexed:
                # Ingest: batch-process VOD, index chunks, then retrieve scored clips
                job_state.stage = "transcribing"

                def _progress_callback(event: dict) -> None:
                    if event.get("event") == "batch_completed":
                        job_state.completed_batches = int(
                            event.get("completed_batches", job_state.completed_batches)
                        )
                        total = int(event.get("total_batches", job_state.total_batches))
                        job_state.total_batches = total
                        # Advance stage label based on progress
                        pct = job_state.completed_batches / max(1, total)
                        if pct < 0.5:
                            job_state.stage = "transcribing"
                        else:
                            job_state.stage = "chunking"

                from content_creation.clipper.batch_intake import (
                    BatchIntakeWorkflow,
                    create_sqlite_checkpointer,
                )
                from content_creation.clipper.signals import VideoSignalExtractor

                checkpoint_path = WORKSPACE_ROOT / "clipper_checkpoints.sqlite"
                _conn, checkpointer = create_sqlite_checkpointer(checkpoint_path)

                batch_workflow = BatchIntakeWorkflow(
                    checkpointer=checkpointer,
                    signal_extractor=VideoSignalExtractor(),
                )
                # Inject batch_workflow into the pipeline singleton for this call
                rag_pipeline.batch_workflow = batch_workflow

                clips: list[Union[ScoredClipResult, RagScoredClipResult]] = list(
                    rag_pipeline.ingest_and_score_vod(
                        video_id=source.job_id,
                        video_path=Path(source.local_video_path),
                        duration_seconds=source.duration_seconds,
                        workspace_dir=WORKSPACE_ROOT,
                        source_url=source.source_url,
                        track=payload.track,
                        existing_segments=source.segments,
                        weights=weights,
                        layout_preset=payload.layout_preset,
                        facecam_corner=payload.facecam_corner,
                        top_k=payload.top_k,
                        progress_callback=_progress_callback,
                    )
                )
            else:
                # Already indexed — go straight to search
                job_state.stage = "scoring"
                query = RetrievalQueryContract(
                    mode="intra_vod_highlights",
                    query_text=payload.query_text,
                    video_id=source.job_id,
                    track=payload.track,
                    top_k=payload.top_k,
                    min_duration_sec=20.0,
                    max_duration_sec=65.0,
                )
                clips = list(
                    rag_pipeline.search_library(
                        query=query,
                        weights=weights,
                        layout_preset=payload.layout_preset,
                        facecam_corner=payload.facecam_corner,
                    )
                )
        else:
            job_state.stage = "scoring"
            clips = list(
                pipeline.generate_ranked_clips(
                    source=source,
                    top_k=payload.top_k,
                    weights=weights,
                    layout_preset=payload.layout_preset,
                    facecam_corner=payload.facecam_corner,
                )
            )

        job_state.clips = clips
        job_state.completed_batches = job_state.total_batches
        job_state.stage = "completed"
        job_state.status = "completed"

    except Exception as e:
        job_state.status = "failed"
        job_state.stage = "failed"
        job_state.error_message = (
            str(e).splitlines()[-1] if str(e) else "Internal error"
        )


@router.post(
    "/jobs",
    response_model=ClipperJobResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new video clipping and moment scoring job",
)
def create_clipper_job(
    payload: ClipperJobCreateRequest,
    background_tasks: BackgroundTasks,
    intake_service: MediaIntakeService = Depends(get_intake_service),
    pipeline: ClipScoringPipeline = Depends(get_scoring_pipeline),
    rag_pipeline: VideoRagClipPipeline = Depends(get_rag_pipeline),
) -> ClipperJobResponse:
    """Ingest a YouTube URL or local video, score candidate moments, and return ranked clips."""
    if not payload.youtube_url and not payload.local_video_path:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Either 'youtube_url' or 'local_video_path' must be provided.",
        )

    # ------------------------------------------------------------------
    # Asynchronous background execution mode
    # For YouTube URLs the download happens inside the background worker,
    # so we return 201 immediately.  For local paths we can still return
    # immediately because there is no network wait.
    # ------------------------------------------------------------------
    if payload.background:
        # Derive a stable job_id without downloading first
        if payload.youtube_url:
            from content_creation.clipper.intake import extract_youtube_video_id

            try:
                video_id = extract_youtube_video_id(payload.youtube_url)
            except IntakeError as e:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid YouTube URL: {e}",
                ) from e
            job_id = f"yt_{video_id}"
        else:
            import uuid
            from pathlib import Path as _Path

            stem = _Path(payload.local_video_path).stem  # type: ignore[arg-type]
            job_id = f"local_{stem}_{uuid.uuid4().hex[:8]}"

        job_state = ClipperJobState(
            job_id=job_id,
            status="processing",
            stage="downloading",
            completed_batches=0,
            total_batches=0,  # updated in worker once duration is known
            clip_mode=payload.clip_mode,
            source=None,  # populated in background worker
            clips=[],
            _youtube_url=payload.youtube_url,
            _local_video_path=payload.local_video_path,
            _subtitle_path=payload.subtitle_path,
        )
        CLIPPER_JOBS[job_id] = job_state
        background_tasks.add_task(
            _execute_background_scoring,
            job_id,
            payload,
            pipeline,
            rag_pipeline,
            intake_service,
        )
        return _format_job_response(job_state)

    # ------------------------------------------------------------------
    # Synchronous execution mode — download happens here (blocks request)
    # ------------------------------------------------------------------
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

    weights: Optional[EvaluationWeightsContract] = None
    if payload.weights is not None:
        if isinstance(payload.weights, dict):
            weights = EvaluationWeightsContract(**payload.weights)
        else:
            weights = payload.weights

    try:
        if payload.clip_mode == "rag_hybrid":
            already_indexed = _is_already_indexed(source.job_id, rag_pipeline)
            if not already_indexed:
                from content_creation.clipper.batch_intake import (
                    BatchIntakeWorkflow,
                    create_sqlite_checkpointer,
                )
                from content_creation.clipper.signals import VideoSignalExtractor

                checkpoint_path = WORKSPACE_ROOT / "clipper_checkpoints.sqlite"
                _conn, checkpointer = create_sqlite_checkpointer(checkpoint_path)
                batch_workflow = BatchIntakeWorkflow(
                    checkpointer=checkpointer,
                    signal_extractor=VideoSignalExtractor(),
                )
                # Inject batch_workflow into the pipeline singleton for this call
                rag_pipeline.batch_workflow = batch_workflow
                clips: list[Union[ScoredClipResult, RagScoredClipResult]] = list(
                    rag_pipeline.ingest_and_score_vod(
                        video_id=source.job_id,
                        video_path=Path(source.local_video_path),
                        duration_seconds=source.duration_seconds,
                        workspace_dir=WORKSPACE_ROOT,
                        source_url=source.source_url,
                        track=payload.track,
                        existing_segments=source.segments,
                        weights=weights,
                        layout_preset=payload.layout_preset,
                        facecam_corner=payload.facecam_corner,
                        top_k=payload.top_k,
                    )
                )
            else:
                query = RetrievalQueryContract(
                    mode="intra_vod_highlights",
                    query_text=payload.query_text,
                    video_id=source.job_id,
                    track=payload.track,
                    top_k=payload.top_k,
                    min_duration_sec=20.0,
                    max_duration_sec=65.0,
                )
                clips = list(
                    rag_pipeline.search_library(
                        query=query,
                        weights=weights,
                        layout_preset=payload.layout_preset,
                        facecam_corner=payload.facecam_corner,
                    )
                )
        else:
            clips = list(
                pipeline.generate_ranked_clips(
                    source=source,
                    top_k=payload.top_k,
                    weights=weights,
                    layout_preset=payload.layout_preset,
                    facecam_corner=payload.facecam_corner,
                )
            )
    except Exception as e:
        clean_err = str(e).splitlines()[-1] if str(e) else "Internal scoring error"
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Scoring failed: {clean_err}",
        ) from e

    windows = compute_batch_windows(source.duration_seconds)
    total_batches = max(1, len(windows))

    job_state = ClipperJobState(
        job_id=source.job_id,
        status="completed",
        stage="completed",
        completed_batches=total_batches,
        total_batches=total_batches,
        clip_mode=payload.clip_mode,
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
    "/search",
    response_model=List[ClipperClipItemResponse],
    status_code=status.HTTP_200_OK,
    summary="Search across indexed Video RAG library",
)
def search_clipper_library(
    payload: ClipperSearchRequest,
    rag_pipeline: VideoRagClipPipeline = Depends(get_rag_pipeline),
) -> List[ClipperClipItemResponse]:
    """Search cross-VOD or intra-VOD highlights across indexed library and return scored clips."""
    try:
        query = RetrievalQueryContract(
            mode=payload.mode,
            query_text=payload.query_text,
            video_id=payload.video_id,
            track=payload.track,
            min_rms_zscore=payload.min_rms_zscore,
            max_silence_ratio=payload.max_silence_ratio,
            min_duration_sec=payload.min_duration_sec,
            max_duration_sec=payload.max_duration_sec,
            required_entities=payload.required_entities,
            top_k=payload.top_k,
        )
        scored_clips = rag_pipeline.search_library(query)
    except Exception as e:
        clean_err = str(e).splitlines()[-1] if str(e) else "Search failed"
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"RAG search error: {clean_err}",
        ) from e

    items: List[ClipperClipItemResponse] = []
    for sc in scored_clips:
        cuts_response = [
            ClipCutRangeResponse(
                start_second=c.start_second,
                end_second=c.end_second,
                spoken_text=c.spoken_text,
                overlay_text=c.overlay_text,
            )
            for c in sc.edl.cuts
        ]
        arc = sc.arc.parent_chunk
        reaction_summary = {
            "rms_zscore": arc.reaction.audio.rms_zscore,
            "silence_ratio": arc.reaction.audio.silence_ratio,
            "scene_cuts_per_min": arc.reaction.visual.scene_cuts_per_min,
            "youtube_heatmap_peak": arc.reaction.visual.youtube_heatmap_peak,
            "composite_energy_score": arc.reaction.composite_energy_score,
            "rrf_score": sc.arc.rrf_score,
        }
        overlay_guardrail = {
            "numeric_delta_verified": sc.overlay_guardrail.numeric_delta_verified,
            "unverified_numbers": list(sc.overlay_guardrail.unverified_numbers),
            "passed": sc.overlay_guardrail.passed,
        }
        items.append(
            ClipperClipItemResponse(
                clip_id=sc.edl.clip_id,
                title=sc.edl.title,
                publish_confidence=sc.edl.publish_confidence,
                total_duration_seconds=sc.edl.total_duration_seconds,
                layout_preset=sc.edl.layout_preset,
                facecam_corner=sc.edl.facecam_corner,
                hook_reason=sc.edl.hook_reason,
                cuts=cuts_response,
                critique=sc.critique,
                used_fallback=sc.used_fallback,
                render_status="not_rendered",
                download_url=None,
                reaction_summary=reaction_summary,
                overlay_guardrail=overlay_guardrail,
                video_id=arc.video_id,
            )
        )
    return items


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

    if not job.source:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job '{job_id}' intake is still in progress.",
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
        default="mp4", description="Output format: 'mp4' (default) or 'edl_json'"
    ),
) -> Any:
    """Download a rendered clip MP4 or retrieve its raw EDL JSON."""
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
        return JSONResponse(content={"edl": target_clip.edl.model_dump(mode="json")})

    # format == "mp4"
    artifact = job.renders.get(clip_id)
    if not artifact or not artifact.output_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Rendered clip MP4 not found for clip '{clip_id}'. Run POST render first.",
        )

    return FileResponse(
        path=artifact.output_path,
        media_type="video/mp4",
        filename=f"{clip_id}.mp4",
    )
