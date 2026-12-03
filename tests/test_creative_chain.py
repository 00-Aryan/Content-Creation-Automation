"""Tests for the Convergent 3-Role Creative Chain and Viral Reel Studio Export."""

import json
from typing import Any, Dict

import pytest

from content_creation.tracks.base import ProductionTopic
from content_creation.tracks.education.models import (
    DirectorCueSheet,
    DirectorScene,
    StrategistOutput,
    ThreeStepHook,
    WriterOutput,
    export_to_viral_reel_studio,
)
from content_creation.tracks.education.plugin import EducationTrackPlugin


def test_creative_chain_enforces_pinned_gate() -> None:
    """Verifies that unpinned topics are strictly rejected from entering the creative chain."""
    plugin = EducationTrackPlugin()
    unpinned_topic = ProductionTopic(
        title="KV Cache Compression Techniques",
        raw_context="Notes on streaming LLM and sliding window attention",
        status="draft",
    )

    with pytest.raises(ValueError, match="must be in PINNED status"):
        plugin.execute_chain(unpinned_topic)


def test_creative_chain_fallback_execution() -> None:
    """Verifies end-to-end execution of the 3-role chain with fallback deterministic output."""
    plugin = EducationTrackPlugin()
    topic = ProductionTopic(
        title="Rotary Positional Embeddings (RoPE)",
        raw_context="How relative positioning is encoded via complex rotations in LLMs.",
        status="pinned",
    )

    strategist, writer, director = plugin.execute_chain(topic)

    # 1. Strategist Output Validation
    assert isinstance(strategist, StrategistOutput)
    assert strategist.pain_point
    assert strategist.common_belief
    assert strategist.contrarian_reality
    assert strategist.proof_hit
    assert strategist.target_emotion
    assert isinstance(strategist.hook, ThreeStepHook)
    assert strategist.hook.context_lean
    assert strategist.hook.scroll_stop_interjection
    assert strategist.hook.contrarian_snapback
    assert len(strategist.full_hook.split()) >= 5

    # 2. Writer Output Validation
    assert isinstance(writer, WriterOutput)
    assert writer.hook_spoken
    assert writer.body_spoken
    assert writer.call_to_action
    assert 35 <= writer.estimated_duration_sec <= 55
    assert writer.word_count > 0
    assert writer.key_takeaway
    # Enforce format-native video CTA: no carousel leak
    assert "swipe" not in writer.call_to_action.lower()
    assert "slide" not in writer.call_to_action.lower()

    # 3. Director Cue Sheet Validation
    assert isinstance(director, DirectorCueSheet)
    words = director.visual_hook_overlay.split()
    assert 2 <= len(words) <= 8
    assert len(director.scenes) >= 3
    for scene in director.scenes:
        assert isinstance(scene, DirectorScene)
        assert scene.scene_number >= 1
        assert scene.visual_cue
        assert scene.spoken_line
        assert scene.sfx_cue
        assert scene.vocal_energy


def test_creative_chain_with_mock_llm_runner() -> None:
    """Verifies that an injected LLM runner can customize every stage."""
    plugin = EducationTrackPlugin()
    topic = ProductionTopic(
        title="Speculative Decoding",
        raw_context="Draft models generate tokens verified in parallel by target models.",
        status="pinned",
    )

    call_count = 0

    def mock_llm_runner(user_prompt: str, system_prompt: str) -> str:
        nonlocal call_count
        call_count += 1
        if "Role: Content Strategist" in system_prompt:
            return json.dumps(
                {
                    "pain_point": "Inference latency is too high.",
                    "common_belief": "Bigger GPUs are the only way to accelerate decoding.",
                    "contrarian_reality": "Speculative decoding 2x throughput on identical hardware.",
                    "proof_hit": "Verified 2.4x speedup on Llama 3 70B.",
                    "target_emotion": "excitement",
                    "hook": {
                        "context_lean": "If you are running local LLMs,",
                        "scroll_stop_interjection": "stop waiting on slow tokens.",
                        "contrarian_snapback": "Speculative decoding doubles your speed without buying new GPUs.",
                    },
                }
            )
        elif "Role: Script Writer" in system_prompt:
            return json.dumps(
                {
                    "hook_spoken": "Stop waiting on slow tokens.",
                    "body_spoken": "A tiny draft model predicts three tokens ahead, and the big model verifies them all at once.",
                    "call_to_action": "Drop a comment with CODE to get the benchmark notebook.",
                    "estimated_duration_sec": 40,
                    "full_script": "Stop waiting on slow tokens. A tiny draft model predicts three tokens ahead. Drop a comment.",
                    "word_count": 85,
                    "key_takeaway": "Speculative decoding verifies draft predictions in parallel.",
                }
            )
        else:
            return json.dumps(
                {
                    "visual_hook_overlay": "DOUBLE YOUR LLM SPEED",
                    "target_duration_sec": 40,
                    "scenes": [
                        {
                            "scene_number": 1,
                            "visual_cue": "Fast typing terminal comparing token velocities",
                            "spoken_line": "Stop waiting on slow tokens.",
                            "sfx_cue": "Digital whoosh",
                            "vocal_energy": "Punchy / High",
                            "duration_sec": 3.0,
                        }
                    ],
                }
            )

    strategist, writer, director = plugin.execute_chain(
        topic, llm_runner=mock_llm_runner
    )
    # strategist -> writer -> strategist critique -> director
    assert call_count == 4
    assert strategist.target_emotion == "excitement"
    assert "tiny draft model" in writer.body_spoken
    assert director.visual_hook_overlay == "DOUBLE YOUR LLM SPEED"


def test_viral_reel_studio_export_contract() -> None:
    """Verifies that cue sheets export to the exact Viral Reel Studio build_reel.py contract."""
    scenes = [
        DirectorScene(
            scene_number=1,
            visual_cue="Split screen showing 1x vs 3x GPU utilization graphs",
            spoken_line="Stop wasting memory on quadratic attention.",
            sfx_cue="Glitch hit",
            vocal_energy="Urgent punchy",
            duration_sec=3.5,
        ),
        DirectorScene(
            scene_number=2,
            visual_cue="Animation of tile-based SRAM memory loading",
            spoken_line="FlashAttention calculates softmax in chunks directly on SRAM.",
            sfx_cue="Digital hum",
            vocal_energy="Authoritative calm",
            duration_sec=35.0,
        ),
        DirectorScene(
            scene_number=3,
            visual_cue="Github repo banner with comment animation",
            spoken_line="Comment REEL for the CUDA implementation link.",
            sfx_cue="Soft chime",
            vocal_energy="Inviting",
            duration_sec=4.0,
        ),
    ]

    cue_sheet = DirectorCueSheet(
        visual_hook_overlay="FLASH ATTENTION SECRETS",
        scenes=scenes,
        target_duration_sec=42,
    )

    payload = cue_sheet.to_viral_reel_studio(title="FlashAttention Deep Dive")

    # Contract verification
    assert payload["title"] == "FlashAttention Deep Dive"
    assert payload["visual_hook"] == "FLASH ATTENTION SECRETS"
    assert "Stop wasting memory" in payload["voiceover_text"]
    assert "CUDA implementation" in payload["voiceover_text"]
    assert len(payload["scenes"]) == 3

    first_scene = payload["scenes"][0]
    assert first_scene["scene_number"] == 1
    assert (
        first_scene["visual_cue"]
        == "Split screen showing 1x vs 3x GPU utilization graphs"
    )
    assert first_scene["spoken_line"] == "Stop wasting memory on quadratic attention."
    assert first_scene["sfx_cue"] == "Glitch hit"
    assert first_scene["vocal_energy"] == "Urgent punchy"
