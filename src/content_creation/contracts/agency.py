"""Agency and rubric contracts for multi-agent synthesis and steering (Lane 0)."""

from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class EvaluationWeightsContract(BaseModel):
    """Dynamic weightage sliders for Strategist steering."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    hook_tension: float = Field(
        default=0.30,
        ge=0.0,
        le=1.0,
        description="Curiosity / Scroll-Stop Contrarian Premise",
    )
    info_density: float = Field(
        default=0.25,
        ge=0.0,
        le=1.0,
        description="Save-worthy actionable frameworks, zero fluff",
    )
    value_delta: float = Field(
        default=0.25,
        ge=0.0,
        le=1.0,
        description="Before-vs-After paradigm shift",
    )
    technical_precision: float = Field(
        default=0.20,
        ge=0.0,
        le=1.0,
        description="Accurate domain terminology and concrete mechanics",
    )

    @model_validator(mode="after")
    def validate_weights_sum(self) -> "EvaluationWeightsContract":
        total = (
            self.hook_tension
            + self.info_density
            + self.value_delta
            + self.technical_precision
        )
        if total <= 0.0:
            raise ValueError("Sum of evaluation weights must be > 0.0")
        return self

    def normalized(self) -> "EvaluationWeightsContract":
        """Pure helper returning a new contract with weights normalized to sum to 1.0."""
        total = (
            self.hook_tension
            + self.info_density
            + self.value_delta
            + self.technical_precision
        )
        raw = [
            self.hook_tension / total,
            self.info_density / total,
            self.value_delta / total,
            self.technical_precision / total,
        ]
        rounded = [round(x, 4) for x in raw]
        diff = round(1.0 - sum(rounded), 4)
        if diff != 0:
            max_idx = max(range(4), key=lambda i: raw[i])
            rounded[max_idx] = round(rounded[max_idx] + diff, 4)
        return EvaluationWeightsContract(
            hook_tension=rounded[0],
            info_density=rounded[1],
            value_delta=rounded[2],
            technical_precision=rounded[3],
        )


class RoleOverlayContract(BaseModel):
    """Role-specific behavioral rules for agent personas."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    writer_rules: tuple[str, ...] = Field(default_factory=tuple)
    strategist_rules: tuple[str, ...] = Field(default_factory=tuple)
    director_rules: tuple[str, ...] = Field(default_factory=tuple)


class DomainPluginContract(BaseModel):
    """Plug-and-play niche profile defining target audience, rules, and scoring defaults."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    plugin_id: str = Field(..., min_length=1, description="Non-empty slug, e.g. 'ai_engineering'")
    domain_name: str = Field(..., min_length=1, description="Display name of the domain")
    target_personas: tuple[str, ...] = Field(..., min_length=1, description="Target personas (min 1)")
    audience_pain_points: tuple[str, ...] = Field(..., min_length=1, description="Audience pain points (min 1)")
    content_formats: tuple[str, ...] = Field(..., min_length=1, description="Supported content formats (min 1)")
    default_weights: EvaluationWeightsContract = Field(default_factory=EvaluationWeightsContract)
    approval_threshold: float = Field(default=7.5, ge=1.0, le=10.0, description="Score threshold for approval")
    banned_patterns: tuple[str, ...] = Field(default_factory=tuple, description="Domain-specific slop phrases/tropes")
    role_overlays: RoleOverlayContract = Field(default_factory=RoleOverlayContract)

    @model_validator(mode="after")
    def validate_plugin(self) -> "DomainPluginContract":
        if not self.plugin_id.strip():
            raise ValueError("plugin_id cannot be blank")
        if not self.domain_name.strip():
            raise ValueError("domain_name cannot be blank")
        if any(not p.strip() for p in self.target_personas):
            raise ValueError("target_personas entries cannot be blank")
        if any(not p.strip() for p in self.audience_pain_points):
            raise ValueError("audience_pain_points entries cannot be blank")
        if any(not f.strip() for f in self.content_formats):
            raise ValueError("content_formats entries cannot be blank")
        return self


SectionType = Literal["hook", "setup", "core_insight", "proof", "cta"]


class SectionRevisionContract(BaseModel):
    """Specific section failure and rewrite directive."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    section: SectionType
    issue: str = Field(..., min_length=1, description="Specific failure diagnosis")
    concrete_fix: str = Field(..., min_length=1, description="Actionable rewrite directive for the Writer")

    @model_validator(mode="after")
    def validate_section(self) -> "SectionRevisionContract":
        if not self.issue.strip():
            raise ValueError("issue cannot be blank")
        if not self.concrete_fix.strip():
            raise ValueError("concrete_fix cannot be blank")
        return self


class StrategistCritiqueContract(BaseModel):
    """Quantitative feedback loop payload generated by the Strategist."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    hook_tension_score: float = Field(..., ge=0.0, le=10.0)
    info_density_score: float = Field(..., ge=0.0, le=10.0)
    value_delta_score: float = Field(..., ge=0.0, le=10.0)
    technical_precision_score: float = Field(..., ge=0.0, le=10.0)
    applied_weights: EvaluationWeightsContract = Field(default_factory=EvaluationWeightsContract)
    approval_threshold: float = Field(default=7.5, ge=1.0, le=10.0)
    weighted_score: float = Field(..., ge=0.0, le=10.0)
    approved: bool
    sentiment_summary: str = Field(default="", description="Concise qualitative audit of viewer psychology")
    failing_sections: tuple[SectionRevisionContract, ...] = Field(default_factory=tuple)
    revision_instructions: str = Field(default="", description="Top-level instruction for the next Writer pass")

    @model_validator(mode="after")
    def validate_critique(self) -> "StrategistCritiqueContract":
        norm_w = self.applied_weights.normalized()
        dot_product = (
            self.hook_tension_score * norm_w.hook_tension
            + self.info_density_score * norm_w.info_density
            + self.value_delta_score * norm_w.value_delta
            + self.technical_precision_score * norm_w.technical_precision
        )
        if abs(self.weighted_score - dot_product) > 1e-2:
            raise ValueError(
                f"weighted_score ({self.weighted_score}) does not match expected dot product "
                f"({dot_product:.4f}) with applied_weights within 1e-2 tolerance"
            )

        if self.approved:
            if self.weighted_score < self.approval_threshold:
                raise ValueError(
                    f"Critique is marked approved=True but weighted_score ({self.weighted_score}) "
                    f"is below approval_threshold ({self.approval_threshold})"
                )
        else:
            has_failing = len(self.failing_sections) > 0
            has_instructions = bool(self.revision_instructions.strip())
            if not has_failing and not has_instructions:
                raise ValueError(
                    "Rejected critique (approved=False) must have at least one failing_sections entry "
                    "or non-empty revision_instructions"
                )
        return self

    @classmethod
    def from_scores(
        cls,
        *,
        hook_tension_score: float,
        info_density_score: float,
        value_delta_score: float,
        technical_precision_score: float,
        applied_weights: Optional[EvaluationWeightsContract] = None,
        approval_threshold: float = 7.5,
        sentiment_summary: str = "",
        failing_sections: tuple[SectionRevisionContract, ...] = (),
        revision_instructions: str = "",
    ) -> "StrategistCritiqueContract":
        weights = applied_weights if applied_weights is not None else EvaluationWeightsContract()
        norm_w = weights.normalized()
        dot_product = (
            hook_tension_score * norm_w.hook_tension
            + info_density_score * norm_w.info_density
            + value_delta_score * norm_w.value_delta
            + technical_precision_score * norm_w.technical_precision
        )
        weighted_score = round(dot_product, 2)
        approved = weighted_score >= approval_threshold

        return cls(
            hook_tension_score=hook_tension_score,
            info_density_score=info_density_score,
            value_delta_score=value_delta_score,
            technical_precision_score=technical_precision_score,
            applied_weights=weights,
            approval_threshold=approval_threshold,
            weighted_score=weighted_score,
            approved=approved,
            sentiment_summary=sentiment_summary,
            failing_sections=tuple(failing_sections),
            revision_instructions=revision_instructions,
        )


VisualCueType = Literal[
    "diagram",
    "code_diff",
    "terminal_output",
    "architecture_flow",
    "benchmark_chart",
    "text_overlay",
    "talking_head_callout",
]


class DirectorVisualCueContract(BaseModel):
    """Anti-slop visual execution cue for a single script beat."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    beat_index: int = Field(..., ge=1, description="Sequential beat index >= 1")
    start_second: float = Field(..., ge=0.0, description="Start time in seconds >= 0.0")
    end_second: float = Field(..., description="End time in seconds > start_second")
    spoken_line: str = Field(..., min_length=1, description="Spoken narration/voiceover line")
    visual_type: VisualCueType = Field(..., description="Type of visual cue")
    visual_description: str = Field(
        ...,
        min_length=15,
        description="Concrete scene/graphic direction, min 15 chars",
    )
    on_screen_text: str = Field(
        default="",
        max_length=80,
        description="Concise callout text, max 80 chars",
    )

    @model_validator(mode="after")
    def validate_cue(self) -> "DirectorVisualCueContract":
        if self.end_second <= self.start_second:
            raise ValueError(
                f"end_second ({self.end_second}) must be strictly greater than start_second ({self.start_second})"
            )
        if not self.spoken_line.strip():
            raise ValueError("spoken_line cannot be blank")
        if len(self.visual_description.strip()) < 15:
            raise ValueError(
                f"visual_description must be at least 15 non-whitespace characters (got {len(self.visual_description.strip())}): "
                "bare 4-word title headers are rejected"
            )
        return self


class DirectorStoryboardContract(BaseModel):
    """Anti-slop visual execution storyboard."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    opening_visual_hook: str = Field(
        ...,
        min_length=15,
        description="Non-empty concrete 0-3s visual direction, min 15 chars",
    )
    cues: tuple[DirectorVisualCueContract, ...] = Field(
        ...,
        min_length=1,
        description="Sequence of director visual cues",
    )
    total_duration_seconds: float = Field(
        default=0.0,
        ge=0.0,
        description="Total duration in seconds matching final cue end_second",
    )

    @model_validator(mode="before")
    @classmethod
    def set_default_total_duration(cls, data: Any) -> Any:
        if isinstance(data, dict):
            cues = data.get("cues")
            if cues and (
                "total_duration_seconds" not in data
                or data.get("total_duration_seconds") is None
                or data.get("total_duration_seconds") == 0.0
            ):
                last_cue = cues[-1]
                if isinstance(last_cue, dict) and "end_second" in last_cue:
                    data["total_duration_seconds"] = last_cue["end_second"]
                elif hasattr(last_cue, "end_second"):
                    data["total_duration_seconds"] = last_cue.end_second
        return data

    @model_validator(mode="after")
    def validate_storyboard(self) -> "DirectorStoryboardContract":
        if len(self.opening_visual_hook.strip()) < 15:
            raise ValueError(
                f"opening_visual_hook must be at least 15 non-whitespace characters (got {len(self.opening_visual_hook.strip())})"
            )
        if not self.cues:
            raise ValueError("cues cannot be empty")

        for i in range(len(self.cues)):
            current = self.cues[i]
            if i > 0:
                prev = self.cues[i - 1]
                if current.beat_index <= prev.beat_index:
                    raise ValueError(
                        f"beat_index must be strictly increasing: cue {i} has beat_index {current.beat_index} "
                        f"<= previous cue beat_index {prev.beat_index}"
                    )
                if current.start_second < prev.end_second:
                    raise ValueError(
                        f"Timestamps must not overlap: cue beat {current.beat_index} starts at {current.start_second}s "
                        f"which is before previous cue beat {prev.beat_index} ends at {prev.end_second}s"
                    )

        final_end = self.cues[-1].end_second
        if abs(self.total_duration_seconds - final_end) > 1e-3:
            raise ValueError(
                f"total_duration_seconds ({self.total_duration_seconds}) must match final cue end_second ({final_end})"
            )
        return self
