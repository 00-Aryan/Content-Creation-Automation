"""Agency and rubric contracts for multi-agent synthesis and steering (Lane 0)."""

import math
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

GamingSubmode = Literal["patch_notes", "meta_shift", "clutch_breakdown"]
RankTier = Literal["casual", "ranked_climber", "competitive_esports"]
PacingCue = Literal[
    "hard_cut",
    "zoom_punch",
    "slow_mo_0.5x",
    "freeze_frame",
    "killfeed_pop",
    "b_roll_diagram",
    "normal",
]


class GamingInputsContract(BaseModel):
    """Domain input contract for Gaming & Esports synthesis."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    game_title: str = Field(
        ..., min_length=2, max_length=60, description="Title of the game"
    )
    submode: GamingSubmode = Field(..., description="Active gaming submode")
    patch_version: Optional[str] = Field(
        default=None, max_length=30, description="Patch version identifier"
    )
    source_material: str = Field(
        ...,
        min_length=20,
        description="Raw patch notes, stat table, or clip play-by-play",
    )
    clip_source_timestamp: Optional[str] = Field(
        default=None, description="VOD/clip timestamp window, e.g. '01:14-01:32'"
    )
    target_rank_tier: RankTier = Field(
        default="ranked_climber", description="Target audience rank tier"
    )
    hot_take_angle: Optional[str] = Field(
        default=None, max_length=160, description="Contrarian hook or hot take angle"
    )

    @model_validator(mode="after")
    def validate_submode_requirements(self) -> "GamingInputsContract":
        if self.submode == "clutch_breakdown":
            if not self.clip_source_timestamp or not self.clip_source_timestamp.strip():
                raise ValueError(
                    "clip_source_timestamp is required for 'clutch_breakdown' submode"
                )
        if self.submode == "patch_notes":
            if not self.patch_version or not self.patch_version.strip():
                raise ValueError("patch_version is required for 'patch_notes' submode")
        return self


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

    plugin_id: str = Field(
        ..., min_length=1, description="Non-empty slug, e.g. 'ai_engineering'"
    )
    domain_name: str = Field(
        ..., min_length=1, description="Display name of the domain"
    )
    target_personas: tuple[str, ...] = Field(
        ..., min_length=1, description="Target personas (min 1)"
    )
    audience_pain_points: tuple[str, ...] = Field(
        ..., min_length=1, description="Audience pain points (min 1)"
    )
    content_formats: tuple[str, ...] = Field(
        ..., min_length=1, description="Supported content formats (min 1)"
    )
    default_weights: EvaluationWeightsContract = Field(
        default_factory=EvaluationWeightsContract
    )
    approval_threshold: float = Field(
        default=7.5, ge=1.0, le=10.0, description="Score threshold for approval"
    )
    banned_patterns: tuple[str, ...] = Field(
        default_factory=tuple, description="Domain-specific slop phrases/tropes"
    )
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
    concrete_fix: str = Field(
        ..., min_length=1, description="Actionable rewrite directive for the Writer"
    )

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
    applied_weights: EvaluationWeightsContract = Field(
        default_factory=EvaluationWeightsContract
    )
    approval_threshold: float = Field(default=7.5, ge=1.0, le=10.0)
    weighted_score: float = Field(..., ge=0.0, le=10.0)
    approved: bool
    sentiment_summary: str = Field(
        default="", description="Concise qualitative audit of viewer psychology"
    )
    failing_sections: tuple[SectionRevisionContract, ...] = Field(default_factory=tuple)
    revision_instructions: str = Field(
        default="", description="Top-level instruction for the next Writer pass"
    )
    penalty_total: float = Field(
        default=0.0,
        ge=0.0,
        description="Sum of deterministic deductions (cliche + pacing + ungrounded)",
    )
    penalty_breakdown: dict[str, float] = Field(
        default_factory=dict, description="Itemized penalty deductions"
    )
    effective_score: float = Field(
        default=0.0,
        ge=0.0,
        le=10.0,
        description="Deduction-adjusted score: max(0.0, min(10.0, weighted_score - penalty_total))",
    )
    total_loss: float = Field(
        default=0.0,
        ge=0.0,
        le=10.0,
        description="Total deterministic loss: 10.0 - effective_score",
    )
    publish_confidence: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Deterministic sigmoid publish confidence: 1 / (1 + exp(-k * (effective_score - threshold)))",
    )
    numeric_delta_verified: bool = Field(
        default=True, description="Whether numeric deltas match source_material"
    )
    unverified_numbers: tuple[str, ...] = Field(
        default_factory=tuple,
        description="Numbers/stats flagged as unverified in source",
    )
    clip_cue_coverage: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Proportion of visual beats with concrete clip/source references",
    )

    @model_validator(mode="before")
    @classmethod
    def populate_defaults_before(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # Shallow copy to avoid mutating caller's dict
            data = dict(data)
            # If penalty_total is not provided or 0, check penalty_breakdown
            breakdown = data.get("penalty_breakdown")
            if not data.get("penalty_total") and isinstance(breakdown, dict):
                data["penalty_total"] = round(
                    sum(float(v) for v in breakdown.values()), 4
                )
            elif "penalty_total" not in data or data["penalty_total"] is None:
                data["penalty_total"] = 0.0

            penalty_total = float(data.get("penalty_total", 0.0))
            weighted_score = data.get("weighted_score")

            if "effective_score" not in data or data["effective_score"] is None:
                if weighted_score is not None:
                    data["effective_score"] = round(
                        max(0.0, min(10.0, float(weighted_score) - penalty_total)), 4
                    )
                else:
                    data["effective_score"] = 0.0

            effective_score = float(data.get("effective_score", 0.0))
            if "total_loss" not in data or data["total_loss"] is None:
                data["total_loss"] = round(10.0 - effective_score, 4)

            threshold = float(data.get("approval_threshold", 7.5))
            if "publish_confidence" not in data or data["publish_confidence"] is None:
                margin = effective_score - threshold
                clipped = max(-50.0, min(50.0, -1.5 * margin))
                data["publish_confidence"] = round(1.0 / (1.0 + math.exp(clipped)), 4)

            if "penalty_breakdown" not in data or data["penalty_breakdown"] is None:
                data["penalty_breakdown"] = {}

        return data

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

        expected_effective = round(
            max(0.0, min(10.0, self.weighted_score - self.penalty_total)), 4
        )
        if abs(self.effective_score - expected_effective) > 1e-2:
            raise ValueError(
                f"effective_score ({self.effective_score}) does not match expected weighted_score - penalty_total "
                f"({expected_effective}) within 1e-2 tolerance"
            )

        expected_loss = round(10.0 - self.effective_score, 4)
        if abs(self.total_loss - expected_loss) > 1e-2:
            raise ValueError(
                f"total_loss ({self.total_loss}) does not match expected 10.0 - effective_score ({expected_loss})"
            )

        if self.approved:
            if (
                self.effective_score < self.approval_threshold
                or self.weighted_score < self.approval_threshold
            ):
                raise ValueError(
                    f"Critique is marked approved=True but effective_score ({self.effective_score}) "
                    f"or weighted_score ({self.weighted_score}) is below approval_threshold ({self.approval_threshold})"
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
        cliche_count: int = 0,
        pacing_overflow_seconds: float = 0.0,
        ungrounded_claims_count: int = 0,
        sigmoid_steepness: float = 1.5,
        penalty_breakdown: Optional[dict[str, float]] = None,
        numeric_delta_verified: bool = True,
        unverified_numbers: tuple[str, ...] = (),
        clip_cue_coverage: float = 1.0,
    ) -> "StrategistCritiqueContract":
        weights = (
            applied_weights
            if applied_weights is not None
            else EvaluationWeightsContract()
        )
        norm_w = weights.normalized()
        dot_product = (
            hook_tension_score * norm_w.hook_tension
            + info_density_score * norm_w.info_density
            + value_delta_score * norm_w.value_delta
            + technical_precision_score * norm_w.technical_precision
        )
        weighted_score = round(dot_product, 2)

        if penalty_breakdown is not None:
            breakdown = dict(penalty_breakdown)
            cliche_penalty = breakdown.get(
                "cliche_penalty", round(cliche_count * 1.2, 4)
            )
            pacing_penalty = breakdown.get(
                "pacing_penalty",
                round(min(2.5, max(0.0, pacing_overflow_seconds) * 0.05), 4),
            )
            ungrounded_penalty = breakdown.get(
                "ungrounded_penalty", round(ungrounded_claims_count * 0.8, 4)
            )
        else:
            cliche_penalty = round(cliche_count * 1.2, 4)
            pacing_penalty = round(
                min(2.5, max(0.0, pacing_overflow_seconds) * 0.05), 4
            )
            ungrounded_penalty = round(ungrounded_claims_count * 0.8, 4)

        breakdown = {
            "cliche_penalty": cliche_penalty,
            "pacing_penalty": pacing_penalty,
            "ungrounded_penalty": ungrounded_penalty,
        }
        penalty_total = round(cliche_penalty + pacing_penalty + ungrounded_penalty, 4)
        effective_score = round(max(0.0, min(10.0, weighted_score - penalty_total)), 4)
        total_loss = round(10.0 - effective_score, 4)
        margin = effective_score - approval_threshold
        clipped = max(-50.0, min(50.0, -sigmoid_steepness * margin))
        publish_confidence = round(1.0 / (1.0 + math.exp(clipped)), 4)
        approved = effective_score >= approval_threshold

        sections = list(failing_sections)
        instructions = revision_instructions

        if not approved:
            penalty_notes = []
            if cliche_count > 0:
                penalty_notes.append(
                    f"Remove {cliche_count} banned slop / cliché phrase(s)."
                )
                if not any(s.section in ("hook", "setup") for s in sections):
                    sections.append(
                        SectionRevisionContract(
                            section="hook",
                            issue=f"Detected {cliche_count} banned slop phrase(s)",
                            concrete_fix="Rewrite to eliminate generic AI phrases and ground directly in technical specifics.",
                        )
                    )
            if pacing_overflow_seconds > 0.0:
                penalty_notes.append(
                    f"Pacing overflow: {pacing_overflow_seconds:.1f}s outside target pacing window."
                )
                if not any(s.section == "core_insight" for s in sections):
                    sections.append(
                        SectionRevisionContract(
                            section="core_insight",
                            issue=f"Pacing overflow ({pacing_overflow_seconds:.1f}s outside 25-65s range)",
                            concrete_fix="Condense spoken lines to fit within optimal 25-65s retention window.",
                        )
                    )
            if ungrounded_claims_count > 0:
                penalty_notes.append(
                    f"Ungrounded claims: {ungrounded_claims_count} claim(s) lacking source citations."
                )
                if not any(s.section == "proof" for s in sections):
                    sections.append(
                        SectionRevisionContract(
                            section="proof",
                            issue=f"{ungrounded_claims_count} ungrounded claim(s) detected",
                            concrete_fix="Tie all technical assertions directly to evidence bundle citations.",
                        )
                    )
            if penalty_notes:
                combined_note = " ".join(penalty_notes)
                if instructions.strip():
                    instructions = f"{instructions} {combined_note}".strip()
                else:
                    instructions = f"Score dropped below threshold due to penalties: {combined_note}".strip()
            elif not sections and not instructions.strip():
                instructions = f"Effective score ({effective_score}) below threshold ({approval_threshold}). Refine hook tension and technical depth."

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
            failing_sections=tuple(sections),
            revision_instructions=instructions,
            penalty_total=penalty_total,
            penalty_breakdown=breakdown,
            effective_score=effective_score,
            total_loss=total_loss,
            publish_confidence=publish_confidence,
            numeric_delta_verified=numeric_delta_verified,
            unverified_numbers=unverified_numbers,
            clip_cue_coverage=clip_cue_coverage,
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
    spoken_line: str = Field(
        ..., min_length=1, description="Spoken narration/voiceover line"
    )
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
    pacing_cue: PacingCue = Field(
        default="normal",
        description="Camera / edit pacing cue for high-energy retention",
    )
    source_clip_ref: Optional[str] = Field(
        default=None,
        description="Optional source clip identifier or timestamp reference",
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
