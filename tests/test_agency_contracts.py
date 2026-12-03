"""Tests for Stage 1.1: Frozen Agency & Rubric Contracts (Lane 0)."""

import math

import pytest
from pydantic import ValidationError

from content_creation.contracts.agency import (
    DirectorStoryboardContract,
    DirectorVisualCueContract,
    DomainPluginContract,
    EvaluationWeightsContract,
    RoleOverlayContract,
    SectionRevisionContract,
    StrategistCritiqueContract,
    VisualCueType,
)

# ==============================================================================
# 1. EvaluationWeightsContract Tests
# ==============================================================================


class TestEvaluationWeightsContract:
    """Verifies bounds, normalization, validation, and immutability of EvaluationWeightsContract."""

    def test_default_weights(self):
        """Default weights match specified values and sum to 1.0."""
        weights = EvaluationWeightsContract()
        assert weights.hook_tension == 0.30
        assert weights.info_density == 0.25
        assert weights.value_delta == 0.25
        assert weights.technical_precision == 0.20
        total = (
            weights.hook_tension
            + weights.info_density
            + weights.value_delta
            + weights.technical_precision
        )
        assert math.isclose(total, 1.0)

    @pytest.mark.parametrize(
        "field,invalid_val",
        [
            ("hook_tension", -0.01),
            ("hook_tension", 1.01),
            ("info_density", -0.1),
            ("info_density", 1.5),
            ("value_delta", -0.05),
            ("value_delta", 2.0),
            ("technical_precision", -1.0),
            ("technical_precision", 1.001),
        ],
    )
    def test_bounds_rejection(self, field, invalid_val):
        """Values strictly outside [0.0, 1.0] must be rejected."""
        kwargs = {field: invalid_val}
        with pytest.raises(ValidationError):
            EvaluationWeightsContract(**kwargs)

    def test_all_zero_weights_rejection(self):
        """All-zero weights (sum <= 0.0) must be rejected."""
        with pytest.raises(
            ValidationError, match="Sum of evaluation weights must be > 0.0"
        ):
            EvaluationWeightsContract(
                hook_tension=0.0,
                info_density=0.0,
                value_delta=0.0,
                technical_precision=0.0,
            )

    def test_normalized_sums_to_one_and_is_pure(self):
        """normalized() returns a new instance summing to exactly 1.0 without mutating self."""
        original = EvaluationWeightsContract(
            hook_tension=0.6,
            info_density=0.6,
            value_delta=0.6,
            technical_precision=0.6,
        )
        norm = original.normalized()

        # Check purity (original untouched)
        assert original.hook_tension == 0.6
        assert original.info_density == 0.6

        # Check normalized instance sums to 1.0
        assert isinstance(norm, EvaluationWeightsContract)
        norm_sum = (
            norm.hook_tension
            + norm.info_density
            + norm.value_delta
            + norm.technical_precision
        )
        assert math.isclose(norm_sum, 1.0, abs_tol=1e-4)
        assert norm.hook_tension == 0.25
        assert norm.info_density == 0.25
        assert norm.value_delta == 0.25
        assert norm.technical_precision == 0.25

    def test_normalized_asymmetric_weights(self):
        """normalized() cleanly rounds and balances uneven weight distributions."""
        weights = EvaluationWeightsContract(
            hook_tension=0.5,
            info_density=0.2,
            value_delta=0.1,
            technical_precision=0.0,
        )
        norm = weights.normalized()
        norm_sum = (
            norm.hook_tension
            + norm.info_density
            + norm.value_delta
            + norm.technical_precision
        )
        assert math.isclose(norm_sum, 1.0, abs_tol=1e-4)
        assert norm.technical_precision == 0.0

    def test_immutability_and_extra_forbidden(self):
        """Contract must be frozen and forbid extra fields."""
        weights = EvaluationWeightsContract()
        with pytest.raises(ValidationError):
            weights.hook_tension = 0.50

        with pytest.raises(ValidationError):
            EvaluationWeightsContract(extra_field=123)


# ==============================================================================
# 2. RoleOverlayContract & DomainPluginContract Tests
# ==============================================================================


class TestDomainPluginContract:
    """Verifies domain profile contracts, validation, and immutability."""

    def test_valid_domain_plugin(self):
        """Valid plugin instantiates with full nested structures."""
        overlay = RoleOverlayContract(
            writer_rules=("Focus on concrete code snippets", "Explain intuition first"),
            strategist_rules=("Reject shallow summaries",),
            director_rules=("Use terminal outputs for code demos",),
        )
        plugin = DomainPluginContract(
            plugin_id="ai_engineering",
            domain_name="AI Engineering",
            target_personas=("Senior Python Developer", "MLOps Engineer"),
            audience_pain_points=("GPU memory bottlenecks", "Evaluation latency"),
            content_formats=(
                "roadmap",
                "tech_stack_deep_dive",
                "interview_question",
                "system_design",
            ),
            default_weights=EvaluationWeightsContract(
                hook_tension=0.35, technical_precision=0.25
            ),
            approval_threshold=7.8,
            banned_patterns=("In this article we will", "Delve into"),
            role_overlays=overlay,
        )

        assert plugin.plugin_id == "ai_engineering"
        assert plugin.domain_name == "AI Engineering"
        assert len(plugin.target_personas) == 2
        assert len(plugin.content_formats) == 4
        assert plugin.approval_threshold == 7.8
        assert len(plugin.role_overlays.writer_rules) == 2

    @pytest.mark.parametrize(
        "empty_field",
        ["target_personas", "audience_pain_points", "content_formats"],
    )
    def test_empty_required_tuples_rejected(self, empty_field):
        """Required collections must contain at least 1 item."""
        base_args = {
            "plugin_id": "ai_engineering",
            "domain_name": "AI Engineering",
            "target_personas": ("Persona 1",),
            "audience_pain_points": ("Pain 1",),
            "content_formats": ("roadmap",),
        }
        base_args[empty_field] = ()
        with pytest.raises(ValidationError):
            DomainPluginContract(**base_args)

    @pytest.mark.parametrize(
        "blank_field,blank_val",
        [
            ("plugin_id", "   "),
            ("domain_name", ""),
            ("target_personas", ("Valid", "  ")),
            ("audience_pain_points", ("",)),
            ("content_formats", ("   ",)),
        ],
    )
    def test_blank_strings_rejected(self, blank_field, blank_val):
        """Blank or whitespace-only strings must be rejected."""
        base_args = {
            "plugin_id": "ai_engineering",
            "domain_name": "AI Engineering",
            "target_personas": ("Persona 1",),
            "audience_pain_points": ("Pain 1",),
            "content_formats": ("roadmap",),
        }
        base_args[blank_field] = blank_val
        with pytest.raises(ValidationError):
            DomainPluginContract(**base_args)

    def test_approval_threshold_bounds(self):
        """approval_threshold must be between 1.0 and 10.0."""
        base_args = {
            "plugin_id": "ai_eng",
            "domain_name": "AI",
            "target_personas": ("P1",),
            "audience_pain_points": ("Pain 1",),
            "content_formats": ("roadmap",),
        }
        with pytest.raises(ValidationError):
            DomainPluginContract(**base_args, approval_threshold=0.9)

        with pytest.raises(ValidationError):
            DomainPluginContract(**base_args, approval_threshold=10.1)

    def test_extra_fields_forbidden_and_immutability(self):
        """DomainPluginContract must be frozen and extra fields forbidden."""
        plugin = DomainPluginContract(
            plugin_id="ai_eng",
            domain_name="AI",
            target_personas=("P1",),
            audience_pain_points=("Pain 1",),
            content_formats=("roadmap",),
        )
        with pytest.raises(ValidationError):
            plugin.domain_name = "New Name"

        with pytest.raises(ValidationError):
            DomainPluginContract(
                plugin_id="ai_eng",
                domain_name="AI",
                target_personas=("P1",),
                audience_pain_points=("Pain 1",),
                content_formats=("roadmap",),
                unexpected_extra_attr="invalid",
            )


# ==============================================================================
# 3. SectionRevisionContract & StrategistCritiqueContract Tests
# ==============================================================================


class TestStrategistCritiqueContract:
    """Verifies feedback loop contract, dot-product scoring, and steering sliders."""

    def test_section_revision_contract_valid_and_validation(self):
        """SectionRevisionContract validates sections and rejects blank diagnosis/fix."""
        rev = SectionRevisionContract(
            section="hook",
            issue="Hook is generic and asks a boring rhetorical question.",
            concrete_fix="Start directly with the surprising benchmark counter-result.",
        )
        assert rev.section == "hook"

        # Invalid section
        with pytest.raises(ValidationError):
            SectionRevisionContract(
                section="non_existent_section",  # type: ignore[arg-type]
                issue="Some issue",
                concrete_fix="Some fix",
            )

        # Blank diagnosis
        with pytest.raises(ValidationError):
            SectionRevisionContract(section="hook", issue="   ", concrete_fix="Fix")

        # Blank fix
        with pytest.raises(ValidationError):
            SectionRevisionContract(section="hook", issue="Issue", concrete_fix="   ")

    def test_from_scores_deterministic_computation(self):
        """from_scores() deterministically computes weighted_score and approved flag."""
        weights = EvaluationWeightsContract(
            hook_tension=0.40,
            info_density=0.20,
            value_delta=0.20,
            technical_precision=0.20,
        )
        # 8.0*0.4 + 9.0*0.2 + 8.0*0.2 + 7.0*0.2 = 3.2 + 1.8 + 1.6 + 1.4 = 8.0
        critique = StrategistCritiqueContract.from_scores(
            hook_tension_score=8.0,
            info_density_score=9.0,
            value_delta_score=8.0,
            technical_precision_score=7.0,
            applied_weights=weights,
            approval_threshold=7.5,
            sentiment_summary="Viewer retention expected to be high.",
        )

        assert critique.weighted_score == 8.0
        assert critique.approved is True
        assert critique.sentiment_summary == "Viewer retention expected to be high."

    def test_slider_weight_shifts_change_approval_on_same_draft_scores(self):
        """Shifting weight sliders dynamically flips approved status on identical draft scores."""
        # Draft scores: Outstanding hook (9.5), mediocre density/delta/precision (5.5)
        raw_scores = {
            "hook_tension_score": 9.5,
            "info_density_score": 5.5,
            "value_delta_score": 5.5,
            "technical_precision_score": 5.5,
            "approval_threshold": 7.0,
            "revision_instructions": "Focus on deeper technical implementation.",
        }

        # Slider 1: Virality / Hook-heavy steering
        # 9.5*0.70 + 5.5*0.10 + 5.5*0.10 + 5.5*0.10 = 6.65 + 0.55 + 0.55 + 0.55 = 8.30 >= 7.0 -> Approved
        hook_heavy = EvaluationWeightsContract(
            hook_tension=0.70,
            info_density=0.10,
            value_delta=0.10,
            technical_precision=0.10,
        )
        critique_hook = StrategistCritiqueContract.from_scores(
            applied_weights=hook_heavy,
            **raw_scores,
        )
        assert critique_hook.weighted_score == 8.30
        assert critique_hook.approved is True

        # Slider 2: Technical depth / Precision-heavy steering
        # 9.5*0.10 + 5.5*0.30 + 5.5*0.30 + 5.5*0.30 = 0.95 + 1.65 + 1.65 + 1.65 = 5.90 < 7.0 -> Rejected
        precision_heavy = EvaluationWeightsContract(
            hook_tension=0.10,
            info_density=0.30,
            value_delta=0.30,
            technical_precision=0.30,
        )
        critique_precision = StrategistCritiqueContract.from_scores(
            applied_weights=precision_heavy,
            **raw_scores,
        )
        assert critique_precision.weighted_score == 5.90
        assert critique_precision.approved is False

    def test_rejection_of_inconsistent_approved_below_threshold(self):
        """Critique marked approved=True with weighted_score < threshold must be rejected."""
        weights = EvaluationWeightsContract()
        # Dot product with defaults (0.3, 0.25, 0.25, 0.2) and all 5.0 is 5.0
        with pytest.raises(ValidationError, match="below approval_threshold"):
            StrategistCritiqueContract(
                hook_tension_score=5.0,
                info_density_score=5.0,
                value_delta_score=5.0,
                technical_precision_score=5.0,
                applied_weights=weights,
                approval_threshold=7.5,
                weighted_score=5.0,
                approved=True,  # Inconsistent! 5.0 < 7.5
                sentiment_summary="Contradictory approval",
                revision_instructions="",
            )

    def test_rejection_of_approved_false_with_empty_feedback(self):
        """Critique marked approved=False without failing_sections or revision_instructions must be rejected."""
        weights = EvaluationWeightsContract()
        with pytest.raises(
            ValidationError,
            match="Rejected critique .* must have at least one failing_sections",
        ):
            StrategistCritiqueContract(
                hook_tension_score=5.0,
                info_density_score=5.0,
                value_delta_score=5.0,
                technical_precision_score=5.0,
                applied_weights=weights,
                approval_threshold=7.5,
                weighted_score=5.0,
                approved=False,
                sentiment_summary="Viewer drops off immediately",
                failing_sections=(),
                revision_instructions="   ",  # Blank!
            )

    def test_acceptance_of_approved_false_with_failing_sections(self):
        """Critique marked approved=False is valid when failing_sections is provided even if revision_instructions is empty."""
        weights = EvaluationWeightsContract()
        rev = SectionRevisionContract(
            section="hook",
            issue="Too slow",
            concrete_fix="Cut first 5 words",
        )
        critique = StrategistCritiqueContract(
            hook_tension_score=5.0,
            info_density_score=5.0,
            value_delta_score=5.0,
            technical_precision_score=5.0,
            applied_weights=weights,
            approval_threshold=7.5,
            weighted_score=5.0,
            approved=False,
            sentiment_summary="Boring start",
            failing_sections=(rev,),
            revision_instructions="",
        )
        assert critique.approved is False
        assert len(critique.failing_sections) == 1

    def test_dot_product_mismatch_rejected(self):
        """weighted_score deviating by > 1e-2 from dot product must raise ValidationError."""
        weights = EvaluationWeightsContract()
        with pytest.raises(
            ValidationError, match="does not match expected dot product"
        ):
            StrategistCritiqueContract(
                hook_tension_score=8.0,
                info_density_score=8.0,
                value_delta_score=8.0,
                technical_precision_score=8.0,
                applied_weights=weights,
                approval_threshold=7.5,
                weighted_score=9.5,  # Dot product is 8.0, 9.5 violates tolerance!
                approved=True,
                sentiment_summary="Mismatched score",
            )


# ==============================================================================
# 4. DirectorVisualCueContract & DirectorStoryboardContract Tests
# ==============================================================================


class TestDirectorStoryboardContracts:
    """Verifies visual cues, storyboard sequencing, timestamps, and anti-slop rules."""

    def test_valid_multi_beat_storyboard(self):
        """Valid multi-beat storyboard with strictly increasing beats and contiguous timestamps."""
        cue1 = DirectorVisualCueContract(
            beat_index=1,
            start_second=0.0,
            end_second=3.0,
            spoken_line="Stop training transformers on full float32 weights.",
            visual_type="talking_head_callout",
            visual_description="Host gestures urgently with contrasting red warning banner overlaid.",
            on_screen_text="Float32 is costing you 4x VRAM",
        )
        cue2 = DirectorVisualCueContract(
            beat_index=2,
            start_second=3.0,
            end_second=8.5,
            spoken_line="Here is what 4-bit NF4 quantization actually does to your tensor memory.",
            visual_type="diagram",
            visual_description="3D memory footprint animation showing weights shrinking from 16GB to 4GB.",
            on_screen_text="NF4 Quantization Mechanics",
        )
        cue3 = DirectorVisualCueContract(
            beat_index=3,
            start_second=8.5,
            end_second=15.0,
            spoken_line="Switch your pipeline today with these two lines of code.",
            visual_type="code_diff",
            visual_description="Split terminal display with side-by-side green addition diff for bitsandbytes config.",
            on_screen_text="pip install bitsandbytes",
        )

        storyboard = DirectorStoryboardContract(
            opening_visual_hook="Close-up screen capture of GPU out-of-memory crash traceback.",
            cues=(cue1, cue2, cue3),
            total_duration_seconds=15.0,
        )

        assert storyboard.opening_visual_hook.startswith("Close-up")
        assert len(storyboard.cues) == 3
        assert storyboard.total_duration_seconds == 15.0

    def test_auto_computed_total_duration_when_omitted(self):
        """When total_duration_seconds is omitted or 0.0, it is auto-populated from final cue."""
        cue = DirectorVisualCueContract(
            beat_index=1,
            start_second=0.0,
            end_second=12.4,
            spoken_line="One single actionable tip.",
            visual_type="terminal_output",
            visual_description="Terminal shows interactive live benchmark executing in real time.",
        )
        storyboard = DirectorStoryboardContract(
            opening_visual_hook="Live streaming benchmark graphs zooming into view.",
            cues=(cue,),
        )
        assert storyboard.total_duration_seconds == 12.4

    def test_short_visual_description_slop_rejected(self):
        """visual_description under 15 characters (e.g. 4-word bare headers) must be rejected."""
        with pytest.raises(ValidationError, match="at least 15"):
            DirectorVisualCueContract(
                beat_index=1,
                start_second=0.0,
                end_second=3.0,
                spoken_line="Narration text here.",
                visual_type="diagram",
                visual_description="Title slide",  # Only 11 chars!
            )

        # Whitespace-only string >= 15 chars must also be rejected by validator
        with pytest.raises(
            ValidationError, match="at least 15 non-whitespace characters"
        ):
            DirectorVisualCueContract(
                beat_index=1,
                start_second=0.0,
                end_second=3.0,
                spoken_line="Narration text here.",
                visual_type="diagram",
                visual_description="               ",  # 15 spaces
            )

    def test_short_opening_visual_hook_rejected(self):
        """opening_visual_hook under 15 characters must be rejected."""
        cue = DirectorVisualCueContract(
            beat_index=1,
            start_second=0.0,
            end_second=3.0,
            spoken_line="Narration line here.",
            visual_type="diagram",
            visual_description="Detailed architectural diagram with animated data packets.",
        )
        with pytest.raises(ValidationError, match="at least 15"):
            DirectorStoryboardContract(
                opening_visual_hook="Show title",  # 10 chars!
                cues=(cue,),
            )

        # Whitespace-only hook >= 15 chars must also be rejected by validator
        with pytest.raises(
            ValidationError, match="at least 15 non-whitespace characters"
        ):
            DirectorStoryboardContract(
                opening_visual_hook="               ",  # 15 spaces
                cues=(cue,),
            )

    def test_end_second_not_greater_than_start_second_rejected(self):
        """end_second <= start_second must be rejected."""
        with pytest.raises(ValidationError, match="strictly greater than start_second"):
            DirectorVisualCueContract(
                beat_index=1,
                start_second=5.0,
                end_second=4.0,  # End before start
                spoken_line="Narration line.",
                visual_type="text_overlay",
                visual_description="Valid visual description that is long enough.",
            )

        with pytest.raises(ValidationError, match="strictly greater than start_second"):
            DirectorVisualCueContract(
                beat_index=1,
                start_second=5.0,
                end_second=5.0,  # End equals start
                spoken_line="Narration line.",
                visual_type="text_overlay",
                visual_description="Valid visual description that is long enough.",
            )

    def test_overlapping_timestamps_rejected(self):
        """Overlapping timestamps between successive cues must be rejected."""
        cue1 = DirectorVisualCueContract(
            beat_index=1,
            start_second=0.0,
            end_second=5.0,
            spoken_line="First beat narration.",
            visual_type="diagram",
            visual_description="Animated diagram showing initial architecture block.",
        )
        cue2 = DirectorVisualCueContract(
            beat_index=2,
            start_second=4.5,  # Overlaps! Cue 1 ends at 5.0
            end_second=8.0,
            spoken_line="Second beat narration.",
            visual_type="code_diff",
            visual_description="Code diff demonstrating the refactored function call.",
        )
        with pytest.raises(ValidationError, match="Timestamps must not overlap"):
            DirectorStoryboardContract(
                opening_visual_hook="Dramatic cinematic camera pan across server rack.",
                cues=(cue1, cue2),
            )

    def test_non_increasing_beat_index_rejected(self):
        """beat_index must be strictly increasing."""
        cue1 = DirectorVisualCueContract(
            beat_index=2,
            start_second=0.0,
            end_second=3.0,
            spoken_line="First beat narration.",
            visual_type="diagram",
            visual_description="Animated diagram showing initial architecture block.",
        )
        cue2 = DirectorVisualCueContract(
            beat_index=2,  # Duplicate beat_index!
            start_second=3.0,
            end_second=6.0,
            spoken_line="Second beat narration.",
            visual_type="code_diff",
            visual_description="Code diff demonstrating the refactored function call.",
        )
        with pytest.raises(
            ValidationError, match="beat_index must be strictly increasing"
        ):
            DirectorStoryboardContract(
                opening_visual_hook="Dramatic cinematic camera pan across server rack.",
                cues=(cue1, cue2),
            )

    def test_duration_mismatch_rejected(self):
        """Explicit total_duration_seconds mismatching final cue end_second must be rejected."""
        cue = DirectorVisualCueContract(
            beat_index=1,
            start_second=0.0,
            end_second=10.0,
            spoken_line="Narration line.",
            visual_type="architecture_flow",
            visual_description="Flowchart animating request routing through API gateway.",
        )
        with pytest.raises(ValidationError, match="must match final cue end_second"):
            DirectorStoryboardContract(
                opening_visual_hook="Dynamic opening zoom into microservice cluster architecture.",
                cues=(cue,),
                total_duration_seconds=15.0,  # Does not match cue end (10.0)!
            )

    def test_on_screen_text_max_length(self):
        """on_screen_text exceeding 80 characters must be rejected."""
        long_text = "x" * 81
        with pytest.raises(ValidationError):
            DirectorVisualCueContract(
                beat_index=1,
                start_second=0.0,
                end_second=5.0,
                spoken_line="Narration line.",
                visual_type="text_overlay",
                visual_description="Text overlay callout highlighting key latency metric.",
                on_screen_text=long_text,
            )
