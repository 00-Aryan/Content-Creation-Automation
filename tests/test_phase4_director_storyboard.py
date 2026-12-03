"""Unit and integration tests for Phase 4: Multimodal Director Alignment & Storyboard Contracts."""

import json
from pathlib import Path
from typing import Generator, Tuple

import pytest
from fastapi.testclient import TestClient

from content_creation.api.app import create_app
from content_creation.api.dependencies import get_service_client
from content_creation.application.context import ApplicationContext
from content_creation.contracts.agency import (
    DirectorStoryboardContract,
    DirectorVisualCueContract,
    EvaluationWeightsContract,
    StrategistCritiqueContract,
)
from content_creation.models.topic import ScoredTopicItem, TopicCategory, TopicStatus
from content_creation.tracks.base import ProductionTopic
from content_creation.tracks.education.models import (
    DirectorCueSheet,
    StrategistOutput,
    WriterOutput,
)
from content_creation.tracks.education.plugin import (
    CreativeChainResult,
    EducationTrackPlugin,
)
from content_creation.ui.services.client import ServiceClient


@pytest.fixture
def phase4_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Tuple[TestClient, ServiceClient, ApplicationContext], None, None]:
    """Isolated environment with seeded topic for Phase 4 storyboard verification."""
    (tmp_path / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("CONTENT_FACTORY_ROOT", str(tmp_path))
    monkeypatch.setenv(
        "CONTENT_FACTORY_DB_PATH", str(tmp_path / "data" / "content_factory.db")
    )
    ctx = ApplicationContext.create(base_dir=tmp_path)

    topic_item = ScoredTopicItem(
        id="topic-phase4-storyboard",
        title="Quantization Tradeoffs in Edge LLM Deployment",
        url="https://local/phase4_storyboard",
        source="manual",
        published_at="2026-11-23T00:00:00Z",
        excerpt="AWQ and GPTQ quantization benchmarks on memory constrained hardware.",
        raw_text="AWQ and GPTQ quantization algorithms reduce VRAM requirements by 75% while preserving perplexity on edge devices.",
        category=TopicCategory.PAPER,
        topic_tags=["quantization", "edge_ai"],
        status=TopicStatus.SCORED,
        priority_score=96.0,
    )
    ctx.storage.save_scored(topic_item)

    client = ServiceClient(ctx=ctx)
    app = create_app()
    app.dependency_overrides[get_service_client] = lambda: client

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client, client, ctx


def _build_prod_topic() -> ProductionTopic:
    return ProductionTopic(
        id="topic-phase4-storyboard",
        title="Quantization Tradeoffs in Edge LLM Deployment",
        raw_context="AWQ and GPTQ quantization algorithms reduce VRAM by 75%.",
        track_id="education",
        source_type="manual",
        status="pinned",
        tags=["quantization", "edge_ai"],
    )


# ==============================================================================
# 1. Live/Mocked Director Returns Valid DirectorStoryboardContract
# ==============================================================================


def test_mocked_director_returns_valid_storyboard_contract():
    """Live/mocked Director generates validated DirectorStoryboardContract with non-overlapping timestamps and concrete cues."""
    plugin = EducationTrackPlugin()
    topic = _build_prod_topic()

    def mock_runner(prompt: str, system: str, role: str = "") -> str:
        if role == "director":
            return json.dumps(
                {
                    "opening_visual_hook": "High-contrast terminal memory diff showing 24GB crashing down to 6GB VRAM allocation",
                    "total_duration_seconds": 43.0,
                    "cues": [
                        {
                            "beat_index": 1,
                            "start_second": 0.0,
                            "end_second": 4.5,
                            "spoken_line": "Stop buying H100 GPUs for basic edge inference.",
                            "visual_type": "terminal_output",
                            "visual_description": "CUDA out-of-memory error flashing red on Linux terminal recording",
                            "on_screen_text": "CUDA OUT OF MEMORY: 24GB Required",
                        },
                        {
                            "beat_index": 2,
                            "start_second": 4.5,
                            "end_second": 25.0,
                            "spoken_line": "AWQ preserves salient weights while quantizing non-critical channels to INT4.",
                            "visual_type": "diagram",
                            "visual_description": "Animated matrix weight distribution diagram highlighting top 1% salient outlier channels in yellow",
                            "on_screen_text": "AWQ: Activation-aware Weight Quantization",
                        },
                        {
                            "beat_index": 3,
                            "start_second": 25.0,
                            "end_second": 38.0,
                            "spoken_line": "Here is the exact benchmark comparison against unquantized FP16.",
                            "visual_type": "benchmark_chart",
                            "visual_description": "Side-by-side throughput bar chart comparing FP16 vs INT4 memory footprint and token latency",
                            "on_screen_text": "75% VRAM Reduction • 99.2% Perplexity Preserved",
                        },
                        {
                            "beat_index": 4,
                            "start_second": 38.0,
                            "end_second": 43.0,
                            "spoken_line": "Drop a comment with QUANT to get the Docker compose setup and quantization script.",
                            "visual_type": "talking_head_callout",
                            "visual_description": "Animated lower-third callout displaying GitHub repository handle and script command",
                            "on_screen_text": "Comment QUANT for full deployment benchmark repo",
                        },
                    ],
                }
            )
        elif role == "strategist_critique":
            return json.dumps(
                {
                    "hook_tension_score": 8.5,
                    "info_density_score": 9.0,
                    "value_delta_score": 8.5,
                    "technical_precision_score": 9.0,
                    "sentiment_summary": "High technical density and strong contrarian premise.",
                    "failing_sections": [],
                    "revision_instructions": "",
                }
            )
        elif role == "writer":
            return json.dumps(
                {
                    "hook_spoken": "Stop buying H100 GPUs for basic edge inference.",
                    "body_spoken": "AWQ preserves salient weights while quantizing non-critical channels to INT4. Here is the exact benchmark comparison against unquantized FP16.",
                    "call_to_action": "Drop a comment with QUANT to get the Docker compose setup and quantization script.",
                    "estimated_duration_sec": 43,
                    "full_script": "Stop buying H100 GPUs for basic edge inference. AWQ preserves salient weights. Drop a comment with QUANT.",
                    "word_count": 55,
                    "key_takeaway": "AWQ cuts VRAM by 75% with zero perplexity loss.",
                }
            )
        else:
            return json.dumps(
                {
                    "pain_point": "VRAM bottlenecks on edge hardware.",
                    "common_belief": "Quantization destroys model perplexity.",
                    "contrarian_reality": "Activation-aware quantization preserves 99% accuracy at 4-bit precision.",
                    "proof_hit": "AWQ benchmark paper.",
                    "target_emotion": "revelation",
                    "hook": {
                        "context_lean": "When deploying edge models,",
                        "scroll_stop_interjection": "stop upgrading your VRAM.",
                        "contrarian_snapback": "Quantize activation outliers instead.",
                    },
                }
            )

    result = plugin.execute_chain(topic, llm_runner=mock_runner)

    assert isinstance(result, CreativeChainResult)
    storyboard = result.storyboard
    assert storyboard is not None
    assert isinstance(storyboard, DirectorStoryboardContract)

    # 1. Opening visual hook is >= 15 chars concrete visual direction
    assert len(storyboard.opening_visual_hook.strip()) >= 15
    assert "24GB crashing down to 6GB" in storyboard.opening_visual_hook

    # 2. Cues sequence verification
    assert len(storyboard.cues) == 4
    for i, cue in enumerate(storyboard.cues):
        assert isinstance(cue, DirectorVisualCueContract)
        assert cue.beat_index == i + 1
        assert cue.end_second > cue.start_second
        assert len(cue.visual_description.strip()) >= 15
        assert len(cue.on_screen_text) <= 80
        if i > 0:
            # Non-overlapping
            prev = storyboard.cues[i - 1]
            assert cue.start_second >= prev.end_second

    # 3. Total duration matches final cue
    assert (
        abs(storyboard.total_duration_seconds - storyboard.cues[-1].end_second) < 1e-3
    )

    # 4. Backward compatible DirectorCueSheet unpacking
    strat, writer, director = result
    assert isinstance(director, DirectorCueSheet)
    assert len(director.scenes) == 4


# ==============================================================================
# 2. Offline Fallback Produces Valid DirectorStoryboardContract
# ==============================================================================


def test_offline_fallback_produces_valid_storyboard_contract():
    """Offline/fallback generation produces a valid, deterministic DirectorStoryboardContract."""
    plugin = EducationTrackPlugin()
    topic = _build_prod_topic()

    result = plugin.execute_chain(topic, llm_runner=None)

    assert isinstance(result, CreativeChainResult)
    storyboard = result.storyboard
    assert storyboard is not None
    assert isinstance(storyboard, DirectorStoryboardContract)

    # 1. Concrete opening visual hook
    assert len(storyboard.opening_visual_hook.strip()) >= 15
    assert "Dynamic kinetic typography" in storyboard.opening_visual_hook

    # 2. Non-overlapping cues
    assert len(storyboard.cues) >= 3
    for i, cue in enumerate(storyboard.cues):
        assert cue.beat_index == i + 1
        assert cue.end_second > cue.start_second
        assert len(cue.visual_description.strip()) >= 15
        if i > 0:
            assert cue.start_second >= storyboard.cues[i - 1].end_second

    # 3. Final duration matches
    assert (
        abs(storyboard.total_duration_seconds - storyboard.cues[-1].end_second) < 1e-3
    )

    # 4. DirectorCueSheet unpacking compatibility
    strat, writer, director = result
    assert isinstance(director, DirectorCueSheet)
    assert len(director.scenes) >= 3


# ==============================================================================
# 3. API Serialization of Phase 4 Multimodal Artifacts
# ==============================================================================


def test_api_generate_script_serializes_phase4_fields(
    phase4_env: Tuple[TestClient, ServiceClient, ApplicationContext],
):
    """POST /scripts/generate cleanly serializes storyboard, critique, revision_count, and used_fallback."""
    test_client, client, ctx = phase4_env

    response = test_client.post(
        "/scripts/generate",
        json={
            "topic_id": "topic-phase4-storyboard",
            "plugin_id": "ai_engineering",
            "weights": {
                "hook_tension": 0.35,
                "info_density": 0.25,
                "value_delta": 0.20,
                "technical_precision": 0.20,
            },
        },
    )

    assert response.status_code == 200
    data = response.json()

    # 1. Core script fields
    assert data["topic_id"] == "topic-phase4-storyboard"
    assert "hook" in data
    assert "script_text" in data
    assert "cta" in data
    assert "opening_visual_hook" in data
    assert len(data["opening_visual_hook"]) >= 15

    # 2. Multimodal Storyboard serialization
    assert "storyboard" in data
    storyboard = data["storyboard"]
    assert storyboard is not None
    assert "opening_visual_hook" in storyboard
    assert "cues" in storyboard
    assert isinstance(storyboard["cues"], list)
    assert len(storyboard["cues"]) >= 3

    for cue in storyboard["cues"]:
        assert "beat_index" in cue
        assert "start_second" in cue
        assert "end_second" in cue
        assert "visual_type" in cue
        assert "visual_description" in cue
        assert "spoken_line" in cue
        assert len(cue["visual_description"]) >= 15

    # 3. Critique & agency fields
    assert "critique" in data
    assert "revision_count" in data
    assert isinstance(data["revision_count"], int)
    assert "used_fallback" in data
    assert isinstance(data["used_fallback"], bool)
    assert "research_status" in data
