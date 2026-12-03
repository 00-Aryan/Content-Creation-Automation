"""Lane 0 Video RAG Contracts for Clipper Foundation.

Defines schemas for batch intake checkpoints, audio/visual/lexical reaction metrics,
VOD video chunks, retrieval queries, and guardrail reports.
Strictly imports Python stdlib + pydantic.
"""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from content_creation.contracts.clipper import TranscriptSegmentContract

RagTrackLabel = Literal["ai_tech_edu", "gaming_esports", "general"]


class BatchCheckpointContract(BaseModel):
    """Checkpoint metadata for a 5-minute VOD processing batch."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    batch_id: str = Field(
        ...,
        description="Unique batch identifier in format {video_id}:b{index:03d}",
    )
    video_id: str = Field(..., description="Unique video identifier")
    batch_index: int = Field(..., ge=0, description="Zero-based batch window index")
    start_second: float = Field(..., ge=0.0, description="Start timestamp in seconds")
    end_second: float = Field(..., description="End timestamp in seconds")
    overlap_seconds: float = Field(
        default=15.0, ge=0.0, description="Overlap with adjacent batches in seconds"
    )
    status: Literal["pending", "completed", "failed"] = Field(
        default="pending", description="Processing status of the batch"
    )
    segment_count: int = Field(
        default=0, ge=0, description="Number of transcript segments in this batch"
    )
    error_message: str | None = Field(
        default=None, description="Error message if batch processing failed"
    )

    @model_validator(mode="after")
    def validate_bounds(self) -> "BatchCheckpointContract":
        if self.end_second <= self.start_second:
            raise ValueError(
                f"end_second ({self.end_second}) must be strictly greater than start_second ({self.start_second})"
            )
        return self


class AudioReactionMetrics(BaseModel):
    """Audio energy, peak volume, silence ratio, and vocal dynamics metrics."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rms_db_mean: float = Field(..., description="Mean audio RMS in dB")
    rms_db_peak: float = Field(..., description="Peak audio RMS in dB")
    rms_zscore: float = Field(..., description="Z-score normalized RMS energy")
    silence_ratio: float = Field(
        ..., ge=0.0, le=1.0, description="Proportion of silence duration within window"
    )
    vocal_energy_variance: float = Field(
        ..., ge=0.0, description="Variance in vocal energy/pitch dynamics"
    )


class VisualPacingMetrics(BaseModel):
    """Scene transition frequency and YouTube viewer retention heatmap metrics."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scene_cut_count: int = Field(..., ge=0, description="Number of scene cuts detected")
    scene_cuts_per_min: float = Field(
        ..., ge=0.0, description="Frequency of visual transitions per minute"
    )
    youtube_heatmap_peak: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Peak viewer engagement from YouTube heatmap if available",
    )
    youtube_heatmap_mean: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Mean viewer engagement from YouTube heatmap if available",
    )


class LexicalDiscourseMetrics(BaseModel):
    """Pacing, density, rhetorical markers, and entity density."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    word_count: int = Field(..., ge=0, description="Total word count in chunk")
    words_per_second: float = Field(
        ..., ge=0.0, description="Speaking rate in words per second"
    )
    wps_zscore: float = Field(..., description="Normalized speaking rate z-score")
    has_question: bool = Field(
        default=False, description="Whether dialogue opens or features a question"
    )
    has_contrarian_marker: bool = Field(
        default=False, description="Presence of 'however', 'actually', 'instead', etc."
    )
    hook_markers: tuple[str, ...] = Field(
        default=(), description="Detected opening or retention hook phrases"
    )
    entities: tuple[str, ...] = Field(
        default=(), description="Salient named entities or topic keywords"
    )


class ReactionMetadata(BaseModel):
    """Composite multimodal reaction signals for a video chunk."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    audio: AudioReactionMetrics = Field(..., description="Audio DSP metrics")
    visual: VisualPacingMetrics = Field(..., description="Visual pacing metrics")
    lexical: LexicalDiscourseMetrics = Field(..., description="Lexical metrics")
    composite_energy_score: float = Field(
        ..., ge=0.0, le=1.0, description="Weighted composite virality energy (0.0..1.0)"
    )


class BatchRawSignalsContract(BaseModel):
    """Raw low-level audio and visual DSP signals extracted across a batch window."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    batch_id: str = Field(..., description="Parent batch identifier")
    rms_frames: tuple[tuple[float, float], ...] = Field(
        default=(), description="Chronological (timestamp_sec, rms_db) frame pairs"
    )
    silence_intervals: tuple[tuple[float, float], ...] = Field(
        default=(), description="Detected silence intervals as (start_sec, end_sec)"
    )
    zcr_variance: float = Field(
        default=0.0, ge=0.0, description="Zero-crossing rate variance across frames"
    )
    scene_cut_timestamps: tuple[float, ...] = Field(
        default=(), description="Detected visual scene transition timestamps in seconds"
    )


class BatchOutputContract(BaseModel):
    """Payload produced by each LangGraph batch task and stored in durable checkpoints."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    checkpoint: BatchCheckpointContract = Field(..., description="Batch checkpoint")
    segments: tuple[TranscriptSegmentContract, ...] = Field(
        default=(), description="Transcript segments in this batch"
    )
    signals: BatchRawSignalsContract = Field(..., description="Raw DSP signals")


class VideoChunkContract(BaseModel):
    """Indexed hierarchical chunk (parent narrative arc or micro-beat) for Video RAG."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    chunk_id: str = Field(..., description="Unique chunk identifier")
    video_id: str = Field(..., description="Source video identifier")
    source_url: str | None = Field(
        default=None, description="Original video URL if available"
    )
    track: RagTrackLabel = Field(
        default="general", description="Content domain track label"
    )
    chunk_level: Literal["micro_beat", "parent_arc"] = Field(
        ..., description="Hierarchy level: parent story arc vs atomic micro beat"
    )
    parent_chunk_id: str | None = Field(
        default=None,
        description="ID of parent arc chunk (required when chunk_level is micro_beat)",
    )
    start_second: float = Field(..., ge=0.0, description="Start timestamp in seconds")
    end_second: float = Field(..., description="End timestamp in seconds")
    text: str = Field(..., min_length=1, description="Transcript text for chunk")
    segment_indices: tuple[int, ...] = Field(
        ..., min_length=1, description="Contained transcript segment indices"
    )
    reaction: ReactionMetadata = Field(
        ..., description="Multimodal reaction signals for this chunk"
    )
    indexed_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC indexing timestamp",
    )

    @model_validator(mode="after")
    def validate_chunk(self) -> "VideoChunkContract":
        if self.end_second <= self.start_second:
            raise ValueError(
                f"end_second ({self.end_second}) must be strictly greater than start_second ({self.start_second})"
            )
        if self.chunk_level == "micro_beat" and not (
            self.parent_chunk_id and self.parent_chunk_id.strip()
        ):
            raise ValueError(
                "parent_chunk_id must be provided when chunk_level is 'micro_beat'"
            )
        return self


class RetrievalQueryContract(BaseModel):
    """Filter and ranking query parameters for Video RAG hybrid search."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mode: Literal["intra_vod_highlights", "cross_vod_search"] = Field(
        ..., description="Retrieval scope mode"
    )
    query_text: str | None = Field(
        default=None, description="Natural language semantic search query"
    )
    video_id: str | None = Field(
        default=None, description="Filter to specific VOD for intra-VOD highlights"
    )
    track: RagTrackLabel | None = Field(
        default=None, description="Optional domain track filter"
    )
    min_rms_zscore: float | None = Field(
        default=None, description="Minimum normalized RMS energy threshold"
    )
    max_silence_ratio: float = Field(
        default=0.35,
        ge=0.0,
        le=1.0,
        description="Maximum tolerated silence ratio (default: 0.35)",
    )
    min_duration_sec: float = Field(
        default=20.0, ge=0.0, description="Minimum clip duration in seconds"
    )
    max_duration_sec: float = Field(
        default=65.0, gt=0.0, description="Maximum clip duration in seconds"
    )
    required_entities: tuple[str, ...] = Field(
        default=(), description="Required keyword entities for candidate match"
    )
    top_k: int = Field(
        default=8, ge=1, le=30, description="Number of ranked candidates to return"
    )

    @model_validator(mode="after")
    def validate_duration_bounds(self) -> "RetrievalQueryContract":
        if self.max_duration_sec <= self.min_duration_sec:
            raise ValueError(
                f"max_duration_sec ({self.max_duration_sec}) must be greater than min_duration_sec ({self.min_duration_sec})"
            )
        return self


class RetrievedArcCandidate(BaseModel):
    """Ranked story arc candidate returned from Video RAG retrieval."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    parent_chunk: VideoChunkContract = Field(
        ..., description="Matched parent arc chunk"
    )
    rrf_score: float = Field(..., description="Reciprocal Rank Fusion or hybrid score")
    matched_micro_beats: tuple[str, ...] = Field(
        default=(), description="IDs of constituent micro-beats matching query"
    )


class OverlayGuardrailReport(BaseModel):
    """Audit report verifying on-screen text numeric accuracy against transcript."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    numeric_delta_verified: bool = Field(
        default=True,
        description="Whether numbers in overlay_text match transcript evidence",
    )
    unverified_numbers: tuple[str, ...] = Field(
        default=(), description="Numeric tokens in overlay missing in transcript"
    )
    passed: bool = Field(
        ..., description="Whether overlay passes guardrails without hallucinated claims"
    )
