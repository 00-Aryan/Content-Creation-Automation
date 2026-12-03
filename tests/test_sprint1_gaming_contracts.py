"""Sprint 1 (Phase 6.1): Lane 0 Gaming Contracts & gaming_esports Domain Profile Tests."""

import pytest
from pydantic import ValidationError

from content_creation.contracts.agency import (
    DirectorVisualCueContract,
    DomainPluginContract,
    EvaluationWeightsContract,
    GamingInputsContract,
    GamingSubmode,
    PacingCue,
    RankTier,
    StrategistCritiqueContract,
)
from content_creation.tracks.education.domain_plugins import DomainPluginRegistry
from content_creation.tracks.education.prompt_overlay import compose_overlay_prompt

# ==============================================================================
# 1. GamingInputsContract Validation & Submode Constraints
# ==============================================================================


def test_gaming_inputs_contract_submode_validation_failures():
    """GamingInputsContract rejects clutch_breakdown without clip_source_timestamp and patch_notes without patch_version."""
    # 1. clutch_breakdown missing clip_source_timestamp
    with pytest.raises(ValidationError) as exc_info:
        GamingInputsContract(
            game_title="Valorant",
            submode="clutch_breakdown",
            source_material="TenZ 1v3 site retake on Haven A with Sheriff against full buy.",
            clip_source_timestamp=None,
        )
    assert "clip_source_timestamp is required for 'clutch_breakdown' submode" in str(
        exc_info.value
    )

    # clutch_breakdown with empty/whitespace timestamp
    with pytest.raises(ValidationError) as exc_info:
        GamingInputsContract(
            game_title="Valorant",
            submode="clutch_breakdown",
            source_material="TenZ 1v3 site retake on Haven A with Sheriff against full buy.",
            clip_source_timestamp="   ",
        )
    assert "clip_source_timestamp is required for 'clutch_breakdown' submode" in str(
        exc_info.value
    )

    # 2. patch_notes missing patch_version
    with pytest.raises(ValidationError) as exc_info:
        GamingInputsContract(
            game_title="Apex Legends",
            submode="patch_notes",
            source_material="Havoc rifle recoil increased by 15%, turbocharger hop-up removed from ground loot.",
            patch_version=None,
        )
    assert "patch_version is required for 'patch_notes' submode" in str(exc_info.value)

    # patch_notes with whitespace patch_version
    with pytest.raises(ValidationError) as exc_info:
        GamingInputsContract(
            game_title="Apex Legends",
            submode="patch_notes",
            source_material="Havoc rifle recoil increased by 15%, turbocharger hop-up removed from ground loot.",
            patch_version="   ",
        )
    assert "patch_version is required for 'patch_notes' submode" in str(exc_info.value)

    # 3. String length constraints
    # game_title min_length=2
    with pytest.raises(ValidationError):
        GamingInputsContract(
            game_title="A",
            submode="meta_shift",
            source_material="Double controller meta dominance across ALGS Year 4 championships.",
        )

    # source_material min_length=20
    with pytest.raises(ValidationError):
        GamingInputsContract(
            game_title="League of Legends",
            submode="meta_shift",
            source_material="Too short",
        )


def test_gaming_inputs_contract_valid_instances_and_immutability():
    """Valid patch_notes, meta_shift, and clutch_breakdown instantiate as frozen contracts."""
    # 1. Valid patch_notes
    patch_input = GamingInputsContract(
        game_title="Valorant",
        submode="patch_notes",
        patch_version="8.11",
        source_material="Iso shield recharge nerfed from 2 kills to 1 per round. Neon slide accuracy buffed 12%.",
        target_rank_tier="ranked_climber",
        hot_take_angle="Iso is dead in Immortal+ lobbies, but Neon is now broken.",
    )
    assert patch_input.game_title == "Valorant"
    assert patch_input.submode == "patch_notes"
    assert patch_input.patch_version == "8.11"
    assert patch_input.target_rank_tier == "ranked_climber"

    # Frozen immutability check
    with pytest.raises(ValidationError):
        patch_input.game_title = "Counter-Strike 2"  # type: ignore[misc]

    # Extra fields forbidden check
    with pytest.raises(ValidationError):
        GamingInputsContract(
            game_title="Valorant",
            submode="patch_notes",
            patch_version="8.11",
            source_material="Iso shield recharge nerfed from 2 kills to 1 per round.",
            unsupported_field=123,  # type: ignore[call-arg]
        )

    # 2. Valid meta_shift
    meta_input = GamingInputsContract(
        game_title="League of Legends",
        submode="meta_shift",
        source_material="ADC items reworked in 14.10, Infinity Edge cost reduced to 3400g, Lethality nerfed on ranged.",
        target_rank_tier="competitive_esports",
        hot_take_angle="Crit ADCs are back to being 2-item raid bosses.",
    )
    assert meta_input.submode == "meta_shift"
    assert meta_input.patch_version is None
    assert meta_input.clip_source_timestamp is None

    # 3. Valid clutch_breakdown
    clutch_input = GamingInputsContract(
        game_title="Counter-Strike 2",
        submode="clutch_breakdown",
        clip_source_timestamp="01:14-01:32",
        source_material="ZywOo 1v3 post-plant on Mirage A site. Fake defuse sound baited second defender into palace.",
        target_rank_tier="casual",
    )
    assert clutch_input.submode == "clutch_breakdown"
    assert clutch_input.clip_source_timestamp == "01:14-01:32"
    assert clutch_input.target_rank_tier == "casual"


# ==============================================================================
# 2. DomainPluginRegistry Discovery & gaming_esports Profile
# ==============================================================================


def test_registry_discovers_both_plugins_and_loads_gaming_esports():
    """DomainPluginRegistry discovers and loads both ai_engineering and gaming_esports cleanly."""
    registry = DomainPluginRegistry()
    plugins = registry.list_plugins()

    assert "ai_engineering" in plugins
    assert "gaming_esports" in plugins

    plugin = registry.get("gaming_esports")
    assert isinstance(plugin, DomainPluginContract)
    assert plugin.plugin_id == "gaming_esports"
    assert plugin.domain_name == "Gaming & Esports"
    assert len(plugin.target_personas) == 3
    assert "Casual player" in plugin.target_personas[0]
    assert len(plugin.audience_pain_points) == 3
    assert "patch notes verbatim" in plugin.audience_pain_points[0]
    assert tuple(plugin.content_formats) == (
        "patch_notes",
        "meta_shift",
        "clutch_breakdown",
    )
    assert plugin.approval_threshold == 7.5

    # Weights verification
    assert plugin.default_weights.hook_tension == 0.35
    assert plugin.default_weights.info_density == 0.25
    assert plugin.default_weights.value_delta == 0.20
    assert plugin.default_weights.technical_precision == 0.20

    # Banned patterns verification
    assert "hey guys" in plugin.banned_patterns
    assert "in this video" in plugin.banned_patterns
    assert "patch just dropped" in plugin.banned_patterns
    assert "show gameplay" in plugin.banned_patterns
    assert "gameplay footage" in plugin.banned_patterns

    # Role overlays verification
    assert len(plugin.role_overlays.writer_rules) == 4
    assert any("135–165 words" in r for r in plugin.role_overlays.writer_rules)
    assert len(plugin.role_overlays.strategist_rules) == 2
    assert any("unverified numbers" in r for r in plugin.role_overlays.strategist_rules)
    assert len(plugin.role_overlays.director_rules) == 2
    assert any(
        "8–12 fast-paced visual beats" in r for r in plugin.role_overlays.director_rules
    )


# ==============================================================================
# 3. Backwards Compatibility: DirectorVisualCueContract & StrategistCritiqueContract
# ==============================================================================


def test_director_visual_cue_contract_backwards_compatibility_and_bounds():
    """DirectorVisualCueContract maintains backwards compatibility and validates new pacing fields."""
    # 1. Existing caller without pacing_cue or source_clip_ref
    cue_legacy = DirectorVisualCueContract(
        beat_index=1,
        start_second=0.0,
        end_second=3.5,
        spoken_line="Iso's double tap shield just got gutted in patch 8.11.",
        visual_type="benchmark_chart",
        visual_description="Split screen comparing old shield duration with new 8.11 nerf.",
        on_screen_text="SHIELD NERFED",
    )
    assert cue_legacy.pacing_cue == "normal"
    assert cue_legacy.source_clip_ref is None

    # 2. Extended caller with gaming pacing cue and clip ref
    cue_gaming = DirectorVisualCueContract(
        beat_index=2,
        start_second=3.5,
        end_second=6.0,
        spoken_line="Notice the micro-flick onto the defuser at exactly 14.2 seconds.",
        visual_type="terminal_output",
        visual_description="Freeze frame zoom punch on crosshair alignment with killfeed flash.",
        on_screen_text="FRAME-BY-FRAME",
        pacing_cue="zoom_punch",
        source_clip_ref="clip_round_14_haven",
    )
    assert cue_gaming.pacing_cue == "zoom_punch"
    assert cue_gaming.source_clip_ref == "clip_round_14_haven"

    # 3. Invalid pacing_cue rejected
    with pytest.raises(ValidationError):
        DirectorVisualCueContract(
            beat_index=3,
            start_second=6.0,
            end_second=9.0,
            spoken_line="Another visual cue line for testing.",
            visual_type="diagram",
            visual_description="Standard visual diagram description exceeding min chars.",
            pacing_cue="invalid_cue",  # type: ignore[arg-type]
        )


def test_strategist_critique_contract_backwards_compatibility_and_new_fields():
    """StrategistCritiqueContract from_scores works unchanged and handles new verification fields."""
    # 1. Existing from_scores caller without new kwargs
    critique_legacy = StrategistCritiqueContract.from_scores(
        hook_tension_score=8.5,
        info_density_score=8.0,
        value_delta_score=8.0,
        technical_precision_score=8.5,
        approval_threshold=7.5,
    )
    assert critique_legacy.approved is True
    assert critique_legacy.numeric_delta_verified is True
    assert critique_legacy.unverified_numbers == ()
    assert critique_legacy.clip_cue_coverage == 1.0

    # 2. from_scores caller with new kwargs
    critique_gaming = StrategistCritiqueContract.from_scores(
        hook_tension_score=8.5,
        info_density_score=8.0,
        value_delta_score=8.0,
        technical_precision_score=8.5,
        approval_threshold=7.5,
        numeric_delta_verified=False,
        unverified_numbers=("15%", "3400g"),
        clip_cue_coverage=0.85,
    )
    assert critique_gaming.numeric_delta_verified is False
    assert critique_gaming.unverified_numbers == ("15%", "3400g")
    assert critique_gaming.clip_cue_coverage == 0.85

    # 3. Bounds validation on clip_cue_coverage (0.0 <= x <= 1.0)
    with pytest.raises(ValidationError):
        StrategistCritiqueContract.from_scores(
            hook_tension_score=8.0,
            info_density_score=8.0,
            value_delta_score=8.0,
            technical_precision_score=8.0,
            clip_cue_coverage=1.5,
        )

    with pytest.raises(ValidationError):
        StrategistCritiqueContract.from_scores(
            hook_tension_score=8.0,
            info_density_score=8.0,
            value_delta_score=8.0,
            technical_precision_score=8.0,
            clip_cue_coverage=-0.1,
        )


# ==============================================================================
# 4. Composable Prompt Overlay with Optional gaming_inputs
# ==============================================================================


def test_compose_overlay_prompt_with_and_without_gaming_inputs():
    """compose_overlay_prompt injects Gaming Context Block when provided and remains identical when omitted."""
    base_prompt = "You are an elite short-form scriptwriter."
    registry = DomainPluginRegistry()
    ai_plugin = registry.get("ai_engineering")
    gaming_plugin = registry.get("gaming_esports")

    # 1. gaming_inputs=None with AI engineering plugin (baseline behavior)
    ai_prompt_without_gaming = compose_overlay_prompt(
        base_prompt=base_prompt,
        role="writer",
        domain_plugin=ai_plugin,
        gaming_inputs=None,
    )
    ai_prompt_default = compose_overlay_prompt(
        base_prompt=base_prompt,
        role="writer",
        domain_plugin=ai_plugin,
    )
    assert ai_prompt_without_gaming == ai_prompt_default
    assert (
        "--- LAYER: GAMING CONTEXT & GROUND TRUTH ---" not in ai_prompt_without_gaming
    )

    # 2. gaming_inputs provided with Gaming & Esports plugin
    gaming_inputs = GamingInputsContract(
        game_title="Valorant",
        submode="patch_notes",
        patch_version="8.11",
        source_material="Iso double-tap duration reduced from 20s to 12s. Kill requirement remains 2.",
        target_rank_tier="ranked_climber",
        hot_take_angle="Iso is unplayable in solo queue after 8.11.",
    )

    gaming_prompt = compose_overlay_prompt(
        base_prompt=base_prompt,
        role="writer",
        domain_plugin=gaming_plugin,
        gaming_inputs=gaming_inputs,
    )

    assert "--- LAYER: DOMAIN PLUGIN PROFILE (Gaming & Esports) ---" in gaming_prompt
    assert "--- LAYER: GAMING CONTEXT & GROUND TRUTH ---" in gaming_prompt
    assert "Game Title: Valorant" in gaming_prompt
    assert (
        "Active Submode: patch_notes (Required Beat Arc: Stat Shock -> Winners/Losers -> Rank Impact)"
        in gaming_prompt
    )
    assert "Target Rank Tier: ranked_climber" in gaming_prompt
    assert "Patch Version: 8.11" in gaming_prompt
    assert (
        "Hot Take Angle: Iso is unplayable in solo queue after 8.11." in gaming_prompt
    )
    assert "VERIFIED SOURCE MATERIAL (Ground Truth):" in gaming_prompt
    assert "Iso double-tap duration reduced from 20s to 12s." in gaming_prompt
