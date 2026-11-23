"""Unified Video RAG Ingestion, Retrieval, Moment Scoring & Guardrail Pipeline.

Connects Tier 1 (Batch Intake), Tier 2 (Seam Stitching & Parent-Child Chunking),
Tier 3 (Hybrid SQLite/ChromaDB Store & RRF Retriever), and Tier 4 (Numeric Guardrails & EDL Builder).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

from content_creation.clipper.batch_intake import BatchIntakeWorkflow
from content_creation.clipper.edl import build_verified_clip_edl
from content_creation.clipper.guardrails import verify_overlay_numbers
from content_creation.clipper.rag_chunker import ParentChildVideoChunker
from content_creation.clipper.rag_store import VideoRAGStore
from content_creation.clipper.retriever import VideoRAGRetriever
from content_creation.clipper.scorer import MomentScorer
from content_creation.clipper.seam_stitcher import stitch_batch_outputs
from content_creation.contracts.agency import (
    EvaluationWeightsContract,
    StrategistCritiqueContract,
)
from content_creation.contracts.clipper import (
    CandidateWindowContract,
    ClipEDLContract,
    ClipLayoutPreset,
    FacecamCorner,
    TranscriptSegmentContract,
    VideoSourceContract,
)
from content_creation.contracts.video_rag import (
    OverlayGuardrailReport,
    RagTrackLabel,
    RetrievalQueryContract,
    RetrievedArcCandidate,
)


@dataclass(frozen=True)
class RagScoredClipResult:
    """Shortlisted short-form clip candidate generated via the Video RAG pipeline."""

    edl: ClipEDLContract
    critique: StrategistCritiqueContract
    arc: RetrievedArcCandidate
    overlay_guardrail: OverlayGuardrailReport
    used_fallback: bool


class VideoRagClipPipeline:
    """Unified pipeline orchestrating Video RAG intake, indexing, retrieval, and scoring."""

    def __init__(
        self,
        store: VideoRAGStore,
        retriever: VideoRAGRetriever,
        scorer: MomentScorer | None = None,
        batch_workflow: BatchIntakeWorkflow | None = None,
        chunker: ParentChildVideoChunker | None = None,
    ) -> None:
        self.store = store
        self.retriever = retriever
        self.scorer = scorer or MomentScorer()
        self.batch_workflow = batch_workflow
        self.chunker = chunker or ParentChildVideoChunker()

    def ingest_and_score_vod(
        self,
        video_id: str,
        video_path: Path,
        duration_seconds: float,
        workspace_dir: Path,
        *,
        source_url: str | None = None,
        track: RagTrackLabel = "general",
        existing_segments: tuple[TranscriptSegmentContract, ...] = (),
        youtube_heatmap: Sequence[tuple[float, float, float]] | None = None,
        weights: EvaluationWeightsContract | None = None,
        layout_preset: ClipLayoutPreset = "center_9_16",
        facecam_corner: FacecamCorner = "top_right",
        top_k: int = 5,
        llm_runner: Callable[[str], dict[str, Any]] | None = None,
        progress_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> list[RagScoredClipResult]:
        """Ingest long-form VOD via batch intake, index chunks, retrieve arcs, and score EDLs."""
        # 1. Tier 1: Batch Intake Workflow
        if self.batch_workflow is None:
            raise RuntimeError("batch_workflow must be provided for full VOD ingestion")

        batch_outputs = self.batch_workflow.run_or_resume(
            video_id=video_id,
            video_path=video_path,
            duration_seconds=duration_seconds,
            workspace_dir=workspace_dir,
            existing_segments=existing_segments,
            resume=True,
            progress_callback=progress_callback,
        )

        # 2. Tier 2: Seam Stitching & Parent-Child Chunking
        stitched_data = stitch_batch_outputs(batch_outputs)
        chunking_result = self.chunker.chunk(
            stitched_data, youtube_heatmap=youtube_heatmap, track=track
        )

        # 3. Tier 3: Index Chunks into Hybrid Store
        self.store.index_chunks(chunking_result)

        # 4. Tier 3: Retrieve Top Narrative Arcs
        query = RetrievalQueryContract(
            mode="intra_vod_highlights",
            video_id=video_id,
            track=track,
            top_k=top_k,
            min_duration_sec=20.0,
            max_duration_sec=65.0,
        )
        retrieved_arcs = self.retriever.retrieve(query)

        # 5. Tier 4: Convert Arcs to CandidateWindows, Score Moments, and Verify EDLs
        source = VideoSourceContract(
            job_id=f"job_{video_id}",
            source_url=source_url or f"https://vod/{video_id}",
            local_video_path=str(video_path),
            title=f"VOD {video_id}",
            duration_seconds=duration_seconds,
            transcript_source="batch_whisper",
            segments=stitched_data.segments,
        )

        results: list[RagScoredClipResult] = []
        for arc in retrieved_arcs:
            p_chunk = arc.parent_chunk
            window = CandidateWindowContract(
                window_id=p_chunk.chunk_id,
                start_second=p_chunk.start_second,
                end_second=p_chunk.end_second,
                transcript_text=p_chunk.text,
                segment_indices=p_chunk.segment_indices,
                word_count=p_chunk.reaction.lexical.word_count,
                words_per_second=p_chunk.reaction.lexical.words_per_second,
            )
            critique, used_fallback = self.scorer.score_candidate_window(
                window=window, weights=weights
            )

            edl = build_verified_clip_edl(
                candidate=window,
                source=source,
                critique=critique,
                layout_preset=layout_preset,
                facecam_corner=facecam_corner,
                llm_runner=llm_runner,
                target_min_seconds=query.min_duration_sec,
                target_max_seconds=query.max_duration_sec,
            )

            guardrail = verify_overlay_numbers(edl.cuts, p_chunk.text)
            results.append(
                RagScoredClipResult(
                    edl=edl,
                    critique=critique,
                    arc=arc,
                    overlay_guardrail=guardrail,
                    used_fallback=used_fallback,
                )
            )

        return results

    def search_library(
        self,
        query: RetrievalQueryContract,
        *,
        weights: EvaluationWeightsContract | None = None,
        layout_preset: ClipLayoutPreset = "center_9_16",
        facecam_corner: FacecamCorner = "top_right",
        llm_runner: Callable[[str], dict[str, Any]] | None = None,
    ) -> list[RagScoredClipResult]:
        """Search across indexed VOD library, returning scored clips and verified EDLs."""
        retrieved_arcs = self.retriever.retrieve(query)
        results: list[RagScoredClipResult] = []

        for arc in retrieved_arcs:
            p_chunk = arc.parent_chunk
            window = CandidateWindowContract(
                window_id=p_chunk.chunk_id,
                start_second=p_chunk.start_second,
                end_second=p_chunk.end_second,
                transcript_text=p_chunk.text,
                segment_indices=p_chunk.segment_indices,
                word_count=p_chunk.reaction.lexical.word_count,
                words_per_second=p_chunk.reaction.lexical.words_per_second,
            )
            critique, used_fallback = self.scorer.score_candidate_window(
                window=window, weights=weights
            )

            source = VideoSourceContract(
                job_id=f"job_{p_chunk.video_id}",
                source_url=p_chunk.source_url or f"https://vod/{p_chunk.video_id}",
                local_video_path=f"vods/{p_chunk.video_id}.mp4",
                title=f"VOD {p_chunk.video_id}",
                duration_seconds=p_chunk.end_second,
                transcript_source="video_rag",
                segments=(
                    TranscriptSegmentContract(
                        segment_index=0,
                        start_second=p_chunk.start_second,
                        end_second=p_chunk.end_second,
                        text=p_chunk.text,
                    ),
                ),
            )

            edl = build_verified_clip_edl(
                candidate=window,
                source=source,
                critique=critique,
                layout_preset=layout_preset,
                facecam_corner=facecam_corner,
                llm_runner=llm_runner,
                target_min_seconds=query.min_duration_sec,
                target_max_seconds=query.max_duration_sec,
            )

            guardrail = verify_overlay_numbers(edl.cuts, p_chunk.text)
            results.append(
                RagScoredClipResult(
                    edl=edl,
                    critique=critique,
                    arc=arc,
                    overlay_guardrail=guardrail,
                    used_fallback=used_fallback,
                )
            )

        return results
