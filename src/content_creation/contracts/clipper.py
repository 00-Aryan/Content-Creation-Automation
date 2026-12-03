"""Lane 0 Clipper Contracts for YouTube Clipper Foundation.

Pure contracts defining layouts, transcript segments, candidate windows,
video sources, cut ranges, and edit decision lists (EDL).
Strictly imports Python stdlib + pydantic.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ClipLayoutPreset = Literal["center_9_16", "split_30_70_gaming", "smoothed_speaker_lock"]
FacecamCorner = Literal["top_left", "top_right", "bottom_left", "bottom_right"]
PacingCue = Literal["rapid", "normal", "slow"]


class TranscriptSegmentContract(BaseModel):
    """Normalized atomic transcript segment with strictly ascending timestamps."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    segment_index: int = Field(
        ..., ge=0, description="Zero-based chronological segment index"
    )
    start_second: float = Field(..., ge=0.0, description="Start time in seconds")
    end_second: float = Field(
        ..., description="End time in seconds, strictly greater than start_second"
    )
    text: str = Field(
        ..., min_length=1, description="Spoken transcript text for this segment"
    )

    @model_validator(mode="after")
    def validate_timestamps(self) -> "TranscriptSegmentContract":
        if self.end_second <= self.start_second:
            raise ValueError(
                f"end_second ({self.end_second}) must be strictly greater than start_second ({self.start_second})"
            )
        return self


class VideoSourceContract(BaseModel):
    """Source video metadata and full parsed transcript segments."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: str = Field(..., description="Unique job or ingestion identifier")
    source_url: str | None = Field(
        default=None, description="Original YouTube or media URL if available"
    )
    local_video_path: str = Field(
        ..., description="Absolute or workspace path to the downloaded video asset"
    )
    title: str = Field(..., description="Video title")
    duration_seconds: float = Field(
        ..., gt=0.0, description="Total video duration in seconds"
    )
    width: int | None = Field(default=None, description="Video frame width in pixels")
    height: int | None = Field(default=None, description="Video frame height in pixels")
    transcript_source: Literal[
        "youtube_manual", "youtube_auto", "local_whisper", "sidecar_vtt"
    ] = Field(..., description="Origin of the ingested transcript")
    segments: tuple[TranscriptSegmentContract, ...] = Field(
        default=(), description="Chronological transcript segments"
    )


class CandidateWindowContract(BaseModel):
    """Sliding-window candidate slice of transcript for downstream viral analysis."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    window_id: str = Field(..., description="Unique window identifier within the job")
    start_second: float = Field(
        ..., ge=0.0, description="Start timestamp of candidate window"
    )
    end_second: float = Field(..., description="End timestamp of candidate window")
    transcript_text: str = Field(
        ..., description="Concatenated transcript text within this window"
    )
    segment_indices: tuple[int, ...] = Field(
        default=(),
        description="Original transcript segment indices contained in this window",
    )
    word_count: int = Field(..., ge=0, description="Total words spoken in this window")
    words_per_second: float = Field(
        ..., ge=0.0, description="Speaking rate in words per second"
    )

    @model_validator(mode="after")
    def validate_window_bounds(self) -> "CandidateWindowContract":
        if self.end_second <= self.start_second:
            raise ValueError(
                f"end_second ({self.end_second}) must be strictly greater than start_second ({self.start_second})"
            )
        return self


class ClipCutRangeContract(BaseModel):
    """Sub-clip cut range representing a single continuous segment in the final EDL."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    start_second: float = Field(
        ..., ge=0.0, description="Cut start timestamp in source video"
    )
    end_second: float = Field(..., description="Cut end timestamp in source video")
    spoken_text: str = Field(
        ..., description="Transcript excerpt spoken during this cut"
    )
    overlay_text: str = Field(
        default="", max_length=45, description="Short on-screen overlay text or hook"
    )
    beat_role: (
        Literal["hook", "setup", "proof_or_breakdown", "payoff", "cta"] | None
    ) = Field(default=None, description="Narrative beat role")
    pacing_cue: PacingCue = Field(default="normal", description="Pacing dynamic cue")
    source_clip_ref: str | None = Field(
        default=None, description="Source clip reference identifier"
    )

    @model_validator(mode="after")
    def validate_cut_bounds(self) -> "ClipCutRangeContract":
        if self.end_second <= self.start_second:
            raise ValueError(
                f"end_second ({self.end_second}) must be strictly greater than start_second ({self.start_second})"
            )
        return self


class ClipEDLContract(BaseModel):
    """Edit Decision List (EDL) defining a final rendered Short/Reel clip."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    clip_id: str = Field(..., description="Unique ID for this clip")
    job_id: str = Field(..., description="Parent intake job ID")
    title: str = Field(..., description="Clip title / headline")
    layout_preset: ClipLayoutPreset = Field(
        default="center_9_16", description="Visual layout preset"
    )
    facecam_corner: FacecamCorner = Field(
        default="top_right", description="Facecam corner position for gaming split"
    )
    cuts: tuple[ClipCutRangeContract, ...] = Field(
        ..., min_length=1, description="Ordered non-overlapping cut ranges"
    )
    total_duration_seconds: float = Field(
        ..., gt=0.0, description="Total duration of all concatenated cuts in seconds"
    )
    publish_confidence: float = Field(
        default=0.5, ge=0.0, le=1.0, description="Algorithmic viral confidence score"
    )
    hook_reason: str = Field(
        default="", description="Reasoning why this clip hook retains viewer attention"
    )

    @model_validator(mode="after")
    def validate_cuts_ordering_and_duration(self) -> "ClipEDLContract":
        for i in range(len(self.cuts) - 1):
            curr_cut = self.cuts[i]
            next_cut = self.cuts[i + 1]
            if curr_cut.start_second >= next_cut.start_second:
                raise ValueError(
                    f"Cuts must be sorted in ascending start_second order: cut {i} starts at "
                    f"{curr_cut.start_second}, cut {i+1} starts at {next_cut.start_second}"
                )
            if curr_cut.end_second > next_cut.start_second:
                raise ValueError(
                    f"Cuts must not overlap: cut {i} ends at {curr_cut.end_second}, "
                    f"cut {i+1} starts at {next_cut.start_second}"
                )

        sum_durations = sum(c.end_second - c.start_second for c in self.cuts)
        if abs(self.total_duration_seconds - sum_durations) > 0.25:
            raise ValueError(
                f"total_duration_seconds ({self.total_duration_seconds}) does not match sum of cut "
                f"durations ({sum_durations:.3f}) within 0.25s tolerance"
            )

        return self
