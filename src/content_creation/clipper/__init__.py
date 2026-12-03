"""Clipper module for Content Creation Automation.

Provides media intake, transcript chunking, moment scoring, verified EDL generation,
local FFmpeg rendering, and Video RAG batch intake, stitching, parent-child chunking,
hybrid FTS5/ChromaDB indexing, RRF retrieval, and numeric guardrails.
"""

from content_creation.clipper.batch_intake import (
    BatchIntakeWorkflow,
    compute_batch_windows,
    create_sqlite_checkpointer,
)
from content_creation.clipper.chunker import build_candidate_windows
from content_creation.clipper.edl import build_verified_clip_edl, verify_and_snap_cuts
from content_creation.clipper.embeddings import (
    EmbeddingProvider,
    FastEmbedProvider,
    HashBagEmbeddingProvider,
    cosine_similarity,
)
from content_creation.clipper.guardrails import verify_overlay_numbers
from content_creation.clipper.intake import (
    IntakeError,
    MediaIntakeService,
    extract_youtube_heatmap_from_job,
    extract_youtube_video_id,
    parse_json3_segments,
    parse_vtt_segments,
)
from content_creation.clipper.pipeline import ClipScoringPipeline, ScoredClipResult
from content_creation.clipper.rag_chunker import (
    ChunkingResult,
    ParentChildVideoChunker,
)
from content_creation.clipper.rag_pipeline import (
    RagScoredClipResult,
    VideoRagClipPipeline,
)
from content_creation.clipper.rag_store import (
    ChromaVectorIndex,
    InMemoryVectorIndex,
    VectorIndexProtocol,
    VideoRAGStore,
)
from content_creation.clipper.renderer import (
    LocalFFmpegRenderer,
    RenderArtifact,
    RenderError,
    escape_ffmpeg_filter_path,
    generate_ass_subtitles,
)
from content_creation.clipper.retriever import (
    VideoRAGRetriever,
    temporal_iou,
)
from content_creation.clipper.scorer import MomentScorer, shortlist_candidate_windows
from content_creation.clipper.seam_stitcher import (
    StitchedVodData,
    stitch_batch_outputs,
)
from content_creation.clipper.signals import (
    VideoSignalExtractor,
    compute_pcm_zcr_variance,
    parse_astats_rms_output,
    parse_scene_timestamps_output,
    parse_silencedetect_output,
    parse_youtube_heatmap,
)
from content_creation.clipper.transcriber import (
    LocalWhisperTranscriber,
    TranscriptionError,
)

__all__ = [
    "BatchIntakeWorkflow",
    "build_candidate_windows",
    "build_verified_clip_edl",
    "ChromaVectorIndex",
    "ChunkingResult",
    "ClipScoringPipeline",
    "compute_batch_windows",
    "compute_pcm_zcr_variance",
    "cosine_similarity",
    "create_sqlite_checkpointer",
    "EmbeddingProvider",
    "escape_ffmpeg_filter_path",
    "extract_youtube_heatmap_from_job",
    "extract_youtube_video_id",
    "FastEmbedProvider",
    "generate_ass_subtitles",
    "HashBagEmbeddingProvider",
    "InMemoryVectorIndex",
    "IntakeError",
    "LocalFFmpegRenderer",
    "LocalWhisperTranscriber",
    "MediaIntakeService",
    "MomentScorer",
    "ParentChildVideoChunker",
    "parse_astats_rms_output",
    "parse_json3_segments",
    "parse_scene_timestamps_output",
    "parse_silencedetect_output",
    "parse_vtt_segments",
    "parse_youtube_heatmap",
    "RagScoredClipResult",
    "RenderArtifact",
    "RenderError",
    "ScoredClipResult",
    "shortlist_candidate_windows",
    "StitchedVodData",
    "stitch_batch_outputs",
    "temporal_iou",
    "TranscriptionError",
    "VectorIndexProtocol",
    "verify_and_snap_cuts",
    "verify_overlay_numbers",
    "VideoRAGRetriever",
    "VideoRAGStore",
    "VideoRagClipPipeline",
    "VideoSignalExtractor",
]
