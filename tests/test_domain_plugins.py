"""Unit tests for Stage 1.2: Modular AI Engineering Plugin Profile and Registry."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from content_creation.contracts.agency import (
    DomainPluginContract,
    EvaluationWeightsContract,
    RoleOverlayContract,
)
from content_creation.tracks.base import ProductionTopic
from content_creation.tracks.education.domain_plugins import DomainPluginRegistry
from content_creation.tracks.education.plugin import EducationTrackPlugin
from content_creation.tracks.education.prompt_overlay import compose_overlay_prompt

# ==============================================================================
# 1. Loading ai_engineering.yaml into DomainPluginContract via Registry
# ==============================================================================


def test_load_ai_engineering_plugin_via_registry():
    """DomainPluginRegistry cleanly loads config/domain_plugins/ai_engineering.yaml into DomainPluginContract."""
    registry = DomainPluginRegistry()
    plugin = registry.get("ai_engineering")

    assert isinstance(plugin, DomainPluginContract)
    assert plugin.plugin_id == "ai_engineering"
    assert plugin.domain_name == "AI Engineering"
    assert len(plugin.target_personas) == 3
    assert "tutorial hell" in plugin.target_personas[0]
    assert len(plugin.audience_pain_points) == 3
    assert (
        "latency, cost, and hallucination constraints" in plugin.audience_pain_points[1]
    )
    assert "production_postmortem" in plugin.content_formats
    assert plugin.approval_threshold == 7.5
    assert len(plugin.banned_patterns) == 7
    assert "delve into" in plugin.banned_patterns

    # Role overlays check
    assert len(plugin.role_overlays.writer_rules) == 4
    assert len(plugin.role_overlays.strategist_rules) == 3
    assert len(plugin.role_overlays.director_rules) == 3

    # Default weights check
    assert plugin.default_weights.hook_tension == 0.30
    assert plugin.default_weights.info_density == 0.25
    assert plugin.default_weights.value_delta == 0.25
    assert plugin.default_weights.technical_precision == 0.20

    # Immutability check
    with pytest.raises(ValidationError):
        plugin.domain_name = "Mutated Domain"  # type: ignore[misc]


# ==============================================================================
# 2. Listing Plugins and Error on Unknown plugin_id
# ==============================================================================


def test_list_plugins_and_unknown_key_error():
    """DomainPluginRegistry lists all plugins and raises clear KeyError for unknown plugin_id."""
    registry = DomainPluginRegistry()
    plugins = registry.list_plugins()

    assert "ai_engineering" in plugins

    with pytest.raises(KeyError) as exc_info:
        registry.get("non_existent_niche")

    error_msg = str(exc_info.value)
    assert "non_existent_niche" in error_msg
    assert "ai_engineering" in error_msg
    assert "Available plugins:" in error_msg


# ==============================================================================
# 3. resolve_weights() Normalized Defaults vs Custom Overrides
# ==============================================================================


def test_resolve_weights_default_and_override():
    """resolve_weights() returns normalized domain defaults or normalized slider overrides."""
    registry = DomainPluginRegistry()

    # 1. Default weights resolution
    resolved_default = registry.resolve_weights("ai_engineering")
    assert isinstance(resolved_default, EvaluationWeightsContract)
    assert resolved_default.hook_tension == 0.30
    assert resolved_default.info_density == 0.25
    assert resolved_default.value_delta == 0.25
    assert resolved_default.technical_precision == 0.20

    # 2. Custom unnormalized override weights (e.g. all 0.5 -> normalized to 0.25 each)
    custom_override = EvaluationWeightsContract(
        hook_tension=0.5,
        info_density=0.5,
        value_delta=0.5,
        technical_precision=0.5,
    )
    resolved_custom = registry.resolve_weights(
        "ai_engineering",
        override_weights=custom_override,
    )
    assert resolved_custom.hook_tension == 0.25
    assert resolved_custom.info_density == 0.25
    assert resolved_custom.value_delta == 0.25
    assert resolved_custom.technical_precision == 0.25


# ==============================================================================
# 4. Plug-and-Play Extensibility via Dropped YAML into tmp_path
# ==============================================================================


def test_plug_and_play_extensibility_with_tmp_path(tmp_path: Path):
    """Confirming new domain profiles load automatically without code changes."""
    custom_plugin_yaml = """
plugin_id: "gaming_esports"
domain_name: "Gaming & Esports"

target_personas:
  - "Competitive FPS player looking to optimize reaction latency"
  - "Aspiring streamer wanting breakdown of pro tournament metas"

audience_pain_points:
  - "Generic gaming news without frame-data analysis"

content_formats:
  - "clutch_breakdown"
  - "meta_tier_list"

default_weights:
  hook_tension: 0.50
  info_density: 0.20
  value_delta: 0.20
  technical_precision: 0.10

approval_threshold: 8.0

banned_patterns:
  - "smash that like button"

role_overlays:
  writer_rules:
    - "Always lead with the final round score tension."
  strategist_rules:
    - "Verify player input latency claims."
  director_rules:
    - "Slow down replay by 50% on headshot moment."
"""
    yaml_file = tmp_path / "gaming_esports.yaml"
    yaml_file.write_text(custom_plugin_yaml.strip(), encoding="utf-8")

    registry = DomainPluginRegistry(plugins_dir=tmp_path)
    assert "gaming_esports" in registry.list_plugins()

    plugin = registry.get("gaming_esports")
    assert plugin.plugin_id == "gaming_esports"
    assert plugin.domain_name == "Gaming & Esports"
    assert len(plugin.target_personas) == 2
    assert plugin.approval_threshold == 8.0
    assert plugin.role_overlays.writer_rules == (
        "Always lead with the final round score tension.",
    )

    weights = registry.resolve_weights("gaming_esports")
    assert weights.hook_tension == 0.50


# ==============================================================================
# 5. prompt_overlay.py Injection and Backwards Compatibility
# ==============================================================================


def test_prompt_overlay_domain_plugin_injection():
    """prompt_overlay injects personas, pain points, banned patterns, role rules, and weights."""
    registry = DomainPluginRegistry()
    plugin = registry.get("ai_engineering")

    base_prompt = "You are the role assistant."

    # 1. Writer role prompt
    writer_prompt = compose_overlay_prompt(
        base_prompt=base_prompt,
        role="writer",
        domain_plugin=plugin,
    )
    assert "--- LAYER: DOMAIN PLUGIN PROFILE (AI Engineering) ---" in writer_prompt
    assert "CS student / fresher trying to break into AI Engineering" in writer_prompt
    assert "Drowning in bloated 6-month roadmaps" in writer_prompt
    assert '"delve into"' in writer_prompt
    assert "ROLE RULES (WRITER):" in writer_prompt
    assert "Never open with textbook history" in writer_prompt
    # Strategist-specific weights should not appear in Writer prompt unless role=strategist
    assert "ACTIVE EVALUATION WEIGHTAGE SLIDERS" not in writer_prompt

    # 2. Strategist role prompt
    strategist_prompt = compose_overlay_prompt(
        base_prompt=base_prompt,
        role="strategist",
        domain_plugin=plugin,
    )
    assert "ROLE RULES (STRATEGIST):" in strategist_prompt
    assert (
        "Reject any draft that reads like a generic blog summary" in strategist_prompt
    )
    assert "ACTIVE EVALUATION WEIGHTAGE SLIDERS" in strategist_prompt
    assert (
        "Hook Tension (Curiosity / Scroll-Stop Contrarian Premise): 0.30"
        in strategist_prompt
    )
    assert "Approval Threshold: 7.5 / 10.0" in strategist_prompt

    # 3. Director role prompt
    director_prompt = compose_overlay_prompt(
        base_prompt=base_prompt,
        role="director",
        domain_plugin=plugin,
    )
    assert "ROLE RULES (DIRECTOR):" in director_prompt
    assert (
        "Never output a bare 4-word all-caps title as a visual hook." in director_prompt
    )

    # 4. Custom slider override passed into strategist overlay
    custom_weights = EvaluationWeightsContract(
        hook_tension=0.50,
        info_density=0.20,
        value_delta=0.20,
        technical_precision=0.10,
    )
    override_prompt = compose_overlay_prompt(
        base_prompt=base_prompt,
        role="strategist",
        domain_plugin=plugin,
        weights=custom_weights,
    )
    assert (
        "Hook Tension (Curiosity / Scroll-Stop Contrarian Premise): 0.50"
        in override_prompt
    )
    assert (
        "Technical Precision (Accurate mechanics and terminology): 0.10"
        in override_prompt
    )


def test_prompt_overlay_backwards_compatibility():
    """Omitting domain_plugin preserves existing layer composition without regressions."""
    base_prompt = "Generic base instruction."
    composed = compose_overlay_prompt(base_prompt=base_prompt)

    assert "Generic base instruction." in composed
    assert "LAYER: VOICE & STYLE GUIDE" in composed
    assert "LAYER: DOMAIN PLUGIN PROFILE" not in composed
    assert "ACTIVE EVALUATION WEIGHTAGE SLIDERS" not in composed


def test_education_track_execute_chain_with_domain_plugin():
    """EducationTrackPlugin forwards domain_plugin through execute_chain."""
    registry = DomainPluginRegistry()
    plugin_contract = registry.get("ai_engineering")

    captured_prompts = {}

    def mock_runner(user_prompt: str, system_prompt: str) -> str:
        if "Strategist Tension & Hook:" in user_prompt:
            captured_prompts["writer"] = system_prompt
            return (
                '{"hook_spoken": "Hook", "body_spoken": "Body", '
                '"call_to_action": "CTA", "estimated_duration_sec": 40, '
                '"full_script": "Hook Body CTA", "word_count": 50, "key_takeaway": "Takeaway"}'
            )
        elif "Writer Script & CTA:" in user_prompt:
            captured_prompts["director"] = system_prompt
            return (
                '{"visual_hook_overlay": "STOP", "scenes": ['
                '{"scene_number": 1, "visual_cue": "Typography", "spoken_line": "Line", '
                '"sfx_cue": "Whoosh", "vocal_energy": "Punchy", "duration_sec": 4.0}'
                '], "target_duration_sec": 40}'
            )
        else:
            captured_prompts["strategist"] = system_prompt
            return (
                '{"pain_point": "P", "common_belief": "B", "contrarian_reality": "R", '
                '"proof_hit": "Hit", "target_emotion": "revelation", '
                '"hook": {"context_lean": "L", "scroll_stop_interjection": "I", "contrarian_snapback": "S"}}'
            )

    track_plugin = EducationTrackPlugin()
    topic = ProductionTopic(
        id="top_plugin_1",
        title="Production RAG Latency",
        raw_context="Context notes",
        status="pinned",
        tags=["ai", "rag"],
    )

    strat, writer, director = track_plugin.execute_chain(
        topic=topic,
        llm_runner=mock_runner,
        domain_plugin=plugin_contract,
    )

    assert "strategist" in captured_prompts
    assert (
        "LAYER: DOMAIN PLUGIN PROFILE (AI Engineering)"
        in captured_prompts["strategist"]
    )
    assert "ACTIVE EVALUATION WEIGHTAGE SLIDERS" in captured_prompts["strategist"]

    assert "writer" in captured_prompts
    assert "ROLE RULES (WRITER):" in captured_prompts["writer"]
    assert "Never open with textbook history" in captured_prompts["writer"]

    assert "director" in captured_prompts
    assert "ROLE RULES (DIRECTOR):" in captured_prompts["director"]
