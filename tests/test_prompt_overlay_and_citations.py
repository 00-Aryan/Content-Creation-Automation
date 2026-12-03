"""Unit tests for composable prompt overlay architecture and evidence citation integration."""

from pathlib import Path
from typing import Any, Dict

import pytest

from content_creation.contracts.evidence import (
    EvidenceBundleContract,
    EvidenceItemContract,
)
from content_creation.tracks.base import ProductionTopic
from content_creation.tracks.education.plugin import EducationTrackPlugin
from content_creation.tracks.education.prompt_overlay import (
    compose_overlay_prompt,
    load_voice_and_style_guide,
)


@pytest.fixture
def sample_evidence_bundle() -> EvidenceBundleContract:
    return EvidenceBundleContract(
        topic_id="top_test_1",
        canonical_url="https://arxiv.org/abs/2405.00001",
        items=[
            EvidenceItemContract(
                evidence_id="ev_arxiv_1",
                source_type="arxiv_abstract",
                title="Decoupled Caching for LLM Serving",
                snippet="Decoupled caching reduces memory consumption by 40% and achieves 3x higher throughput.",
                angle_tag="primary_source",
            ),
            EvidenceItemContract(
                evidence_id="ev_code_2",
                source_type="web_search",
                title="PyTorch Activation Reuse",
                snippet="Using flash-attention with kv-cache page pooling prevents OOM errors on RTX 4090.",
                angle_tag="code_implementation",
            ),
        ],
    )


def test_compose_overlay_prompt_all_layers(
    sample_evidence_bundle: EvidenceBundleContract,
) -> None:
    """Verify complete composition of Base + Voice/Style + Evidence + Operator."""
    base_prompt = "You are the Lead Technical Strategist for educational video content."
    operator_instruction = (
        "Make the hook contrarian and emphasize memory optimizations."
    )

    composed = compose_overlay_prompt(
        base_prompt=base_prompt,
        evidence_bundle=sample_evidence_bundle,
        operator_instruction=operator_instruction,
        role="strategist",
    )

    # 1. Base prompt preserved
    assert base_prompt in composed

    # 2. Voice & style guide section included
    assert "LAYER: VOICE & STYLE GUIDE" in composed
    assert "TONE RULES" in composed

    # 3. Evidence citation context included
    assert "LAYER: GROUND-TRUTH EVIDENCE & CITATIONS" in composed
    assert "[ev_arxiv_1]" in composed
    assert "Decoupled caching reduces memory consumption" in composed
    assert "[ev_code_2]" in composed
    assert "MANDATORY CITATION RULE" in composed

    # 4. Operator instruction included
    assert "LAYER: OPERATOR INSTRUCTION OVERLAY" in composed
    assert "Make the hook contrarian and emphasize memory optimizations" in composed


def test_compose_overlay_prompt_no_evidence_no_operator() -> None:
    """Verify overlay works cleanly when evidence and operator instructions are omitted."""
    base_prompt = "Base role prompt text."
    composed = compose_overlay_prompt(base_prompt=base_prompt)

    assert "Base role prompt text." in composed
    assert "LAYER: VOICE & STYLE GUIDE" in composed
    assert "LAYER: GROUND-TRUTH EVIDENCE & CITATIONS" not in composed
    assert "LAYER: OPERATOR INSTRUCTION OVERLAY" not in composed


def test_education_track_execute_chain_forwards_overlay(
    sample_evidence_bundle: EvidenceBundleContract,
) -> None:
    """Verify EducationTrackPlugin forwards overlay parameters to the mock LLM runner."""
    captured_prompts: Dict[str, str] = {}

    def mock_runner(user_prompt: str, system_prompt: str) -> str:
        # Save system prompt to inspect overlay layers
        if "Strategist Tension & Hook:" in user_prompt:
            captured_prompts["writer"] = system_prompt
            return (
                '{"hook_spoken": "Hook", "body_spoken": "Body citing [ev_arxiv_1]", '
                '"call_to_action": "Comment below", "estimated_duration_sec": 40, '
                '"full_script": "Hook Body citing [ev_arxiv_1] Comment below", '
                '"word_count": 50, "key_takeaway": "Takeaway"}'
            )
        elif "Strategist Strategic Tension & Hook:" in user_prompt:
            # Strategist critique stage (added after this test was written): return a
            # passing audit so the revision loop is skipped and captures stay clean.
            return (
                '{"hook_tension_score": 8.5, "info_density_score": 8.5, '
                '"value_delta_score": 8.5, "technical_precision_score": 8.5, '
                '"revision_instructions": "", "sentiment_summary": "Solid draft."}'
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

    plugin = EducationTrackPlugin()
    topic = ProductionTopic(
        id="top_1",
        title="Decoupled Caching",
        raw_context="Context notes",
        status="pinned",
        tags=["ai", "systems"],
    )

    strat, writer, director = plugin.execute_chain(
        topic=topic,
        llm_runner=mock_runner,
        evidence_bundle=sample_evidence_bundle,
        operator_instruction="Focus on student lab setup",
    )

    assert "strategist" in captured_prompts
    assert "[ev_arxiv_1]" in captured_prompts["strategist"]
    assert "Focus on student lab setup" in captured_prompts["strategist"]

    assert "writer" in captured_prompts
    assert "[ev_arxiv_1]" in captured_prompts["writer"]
    assert "Focus on student lab setup" in captured_prompts["writer"]


def test_fallback_writer_cites_evidence_id(
    sample_evidence_bundle: EvidenceBundleContract,
) -> None:
    """Verify offline fallback writer produces valid citation from attached bundle."""
    plugin = EducationTrackPlugin()
    topic = ProductionTopic(
        id="top_1",
        title="Decoupled Caching",
        raw_context="Context notes",
        status="pinned",
        tags=["ai", "systems"],
    )

    # Execute chain without LLM runner (triggering deterministic fallback)
    strat, writer, director = plugin.execute_chain(
        topic=topic,
        llm_runner=None,
        evidence_bundle=sample_evidence_bundle,
    )

    # The fallback script body must cite the first item's evidence_id
    assert "[ev_arxiv_1]" in writer.body_spoken
    assert "[ev_arxiv_1]" in writer.full_script
