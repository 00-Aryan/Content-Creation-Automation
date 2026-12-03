"""Unit and integration tests for Phase 5: Deterministic Loss & Sigmoid Publish-Confidence Layer."""

import json
import math
from pathlib import Path
from typing import Any, Dict, Generator, List, Tuple

import pytest
from fastapi.testclient import TestClient

from content_creation.api.app import create_app
from content_creation.api.dependencies import get_service_client
from content_creation.application.context import ApplicationContext
from content_creation.contracts.agency import (
    EvaluationWeightsContract,
    SectionRevisionContract,
    StrategistCritiqueContract,
)
from content_creation.models.topic import ScoredTopicItem, TopicCategory, TopicStatus
from content_creation.tracks.base import ProductionTopic
from content_creation.tracks.education.plugin import (
    CreativeChainResult,
    EducationTrackPlugin,
)
from content_creation.ui.services.client import ServiceClient


@pytest.fixture
def phase5_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Tuple[TestClient, ServiceClient, ApplicationContext], None, None]:
    """Isolated environment with seeded topic for creative chain synthesis."""
    (tmp_path / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("CONTENT_FACTORY_ROOT", str(tmp_path))
    monkeypatch.setenv(
        "CONTENT_FACTORY_DB_PATH", str(tmp_path / "data" / "content_factory.db")
    )
    ctx = ApplicationContext.create(base_dir=tmp_path)

    topic_item = ScoredTopicItem(
        id="topic-phase5-confidence",
        title="Zero-Fluff Sigmoid Loss in Multi-Agent Pipelines",
        url="https://local/phase5_confidence",
        source="manual",
        published_at="2026-11-23T00:00:00Z",
        excerpt="Deterministic mathematical loss and sigmoid publish confidence for LLM agent chains.",
        raw_text="Deterministic mathematical loss and sigmoid publish confidence eliminate arbitrary qualitative approvals.",
        category=TopicCategory.PAPER,
        topic_tags=["evals", "mathematics"],
        status=TopicStatus.SCORED,
        priority_score=95.0,
    )
    ctx.storage.save_scored(topic_item)

    client = ServiceClient(ctx=ctx)
    app = create_app()
    app.dependency_overrides[get_service_client] = lambda: client

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client, client, ctx


def _build_prod_topic() -> ProductionTopic:
    return ProductionTopic(
        id="topic-phase5-confidence",
        title="Zero-Fluff Sigmoid Loss in Multi-Agent Pipelines",
        raw_context="Deterministic mathematical loss and sigmoid publish confidence for LLM agent chains.",
        track_id="education",
        source_type="manual",
        status="pinned",
        tags=["evals", "mathematics"],
    )


# ==============================================================================
# 1. Zero-Penalty Draft: Pure Mathematical Properties
# ==============================================================================


def test_zero_penalty_draft_mathematical_properties():
    """Zero penalties maintain effective_score == weighted_score, exact 0.5 confidence at threshold, and > 0.9 well above."""
    weights = EvaluationWeightsContract(
        hook_tension=0.25,
        info_density=0.25,
        value_delta=0.25,
        technical_precision=0.25,
    )

    # 1. Exactly at threshold (effective_score == approval_threshold == 7.5)
    critique_at_thresh = StrategistCritiqueContract.from_scores(
        hook_tension_score=7.5,
        info_density_score=7.5,
        value_delta_score=7.5,
        technical_precision_score=7.5,
        applied_weights=weights,
        approval_threshold=7.5,
        cliche_count=0,
        pacing_overflow_seconds=0.0,
        ungrounded_claims_count=0,
    )
    assert critique_at_thresh.penalty_total == 0.0
    assert critique_at_thresh.effective_score == 7.5
    assert critique_at_thresh.weighted_score == 7.5
    assert critique_at_thresh.total_loss == 2.5  # 10.0 - 7.5
    assert critique_at_thresh.approved is True
    # At margin 0.0: 1 / (1 + exp(0)) == 0.50 exactly
    assert math.isclose(critique_at_thresh.publish_confidence, 0.5, abs_tol=1e-4)

    # 2. Well above threshold (effective_score == 9.2 vs threshold 7.5)
    critique_high = StrategistCritiqueContract.from_scores(
        hook_tension_score=9.2,
        info_density_score=9.2,
        value_delta_score=9.2,
        technical_precision_score=9.2,
        applied_weights=weights,
        approval_threshold=7.5,
        cliche_count=0,
        pacing_overflow_seconds=0.0,
        ungrounded_claims_count=0,
    )
    assert critique_high.penalty_total == 0.0
    assert critique_high.effective_score == 9.2
    assert critique_high.weighted_score == 9.2
    assert critique_high.total_loss == 0.8  # 10.0 - 9.2
    assert critique_high.approved is True
    # margin = 9.2 - 7.5 = 1.7; 1 / (1 + exp(-1.5 * 1.7)) = 1 / (1 + exp(-2.55)) = 0.9276 > 0.90
    assert critique_high.publish_confidence > 0.90


# ==============================================================================
# 2. Cliché and Pacing Penalty Spike & Rejection/Revision Loop
# ==============================================================================


def test_cliche_penalty_spike_and_revision_removal():
    """Raw score of 8.4 drops below 7.5 due to banned slop penalty, triggering revision that cleans it."""
    plugin = EducationTrackPlugin()
    topic = _build_prod_topic()

    writer_drafts: List[Dict[str, Any]] = []
    critique_calls = 0

    def mock_runner(prompt: str, system: str, role: str = "") -> str:
        nonlocal critique_calls
        if role == "writer":
            draft_idx = len(writer_drafts)
            if draft_idx == 0:
                # Draft 1 contains the banned phrase 'game-changer'
                draft = {
                    "hook_spoken": "Here is a game-changer for AI engineering that everyone forgets.",
                    "body_spoken": "Production evals fail when variance is unmeasured. Deterministic bounds save 40% compute.",
                    "call_to_action": "Comment LOSS to review the mathematical proof.",
                    "estimated_duration_sec": 40,
                    "full_script": "Here is a game-changer for AI engineering that everyone forgets. Production evals fail when variance is unmeasured. Deterministic bounds save 40% compute. Comment LOSS to review the mathematical proof.",
                    "word_count": 30,
                    "key_takeaway": "Deterministic bounds prevent variance spikes.",
                }
            else:
                # Draft 2 strips the banned phrase 'game-changer'
                draft = {
                    "hook_spoken": "Here is the critical inflection point for AI engineering that everyone forgets.",
                    "body_spoken": "Production evals fail when variance is unmeasured. Deterministic bounds save 40% compute.",
                    "call_to_action": "Comment LOSS to review the mathematical proof.",
                    "estimated_duration_sec": 40,
                    "full_script": "Here is the critical inflection point for AI engineering that everyone forgets. Production evals fail when variance is unmeasured. Deterministic bounds save 40% compute. Comment LOSS to review the mathematical proof.",
                    "word_count": 30,
                    "key_takeaway": "Deterministic bounds prevent variance spikes.",
                }
            writer_drafts.append(draft)
            return json.dumps(draft)
        elif role == "strategist_critique":
            critique_calls += 1
            # Strategist LLM returns raw dimension scores that yield weighted_score = 8.4
            # (8.4 * 0.3 + 8.4 * 0.25 + 8.4 * 0.25 + 8.4 * 0.2 = 8.4)
            return json.dumps(
                {
                    "hook_tension_score": 8.4,
                    "info_density_score": 8.4,
                    "value_delta_score": 8.4,
                    "technical_precision_score": 8.4,
                    "sentiment_summary": "Solid premise but contains AI buzzwords.",
                    "failing_sections": [],
                    "revision_instructions": "",
                }
            )
        elif role == "director":
            return json.dumps(
                {
                    "opening_visual_hook": "Dynamic split-screen benchmark comparing variance curves with digital glitch riser",
                    "cues": [
                        {
                            "beat_index": 1,
                            "start_second": 0.0,
                            "end_second": 4.0,
                            "spoken_line": "Here is the critical inflection point",
                            "visual_type": "architecture_flow",
                            "visual_description": "Architectural diagram showing deterministic loss computation node in multi-agent graph",
                            "on_screen_text": "Deterministic Loss Architecture",
                        }
                    ],
                    "total_duration_seconds": 40.0,
                }
            )
        else:
            return json.dumps(
                {
                    "pain_point": "Engineers struggle with arbitrary evaluation scores.",
                    "common_belief": "LLM judges are sufficient.",
                    "contrarian_reality": "Deterministic mathematical loss is necessary.",
                    "proof_hit": "Mathematical bounds eliminate variance.",
                    "target_emotion": "revelation",
                    "hook": {
                        "context_lean": "If you build multi-agent systems,",
                        "scroll_stop_interjection": "here is the mathematical reality:",
                        "contrarian_snapback": "Fuzzy qualitative evals fail under scale.",
                    },
                }
            )

    result = plugin.execute_chain(topic, llm_runner=mock_runner, max_revisions=2)

    # Verify that Draft 1 was rejected because 8.4 - 1.2 = 7.2 < 7.5
    # Then revision 1 produced Draft 2 without 'game-changer', yielding 8.4 with 0 penalty -> approved!
    assert isinstance(result, CreativeChainResult)
    assert result.revision_count == 1
    assert result.critique is not None
    assert result.critique.approved is True
    assert result.critique.weighted_score == 8.4
    assert result.critique.effective_score == 8.4
    assert result.critique.penalty_total == 0.0
    assert result.critique.publish_confidence > 0.70
    assert "game-changer" not in result.writer.full_script


def test_penalty_spike_direct_contract():
    """Directly verifies that cliché + pacing overflow penalties drop score and flip approval."""
    weights = EvaluationWeightsContract(
        hook_tension=0.25,
        info_density=0.25,
        value_delta=0.25,
        technical_precision=0.25,
    )
    # Raw score: 8.4 across all dimensions -> weighted_score = 8.4
    # Penalties:
    # 1 cliche -> 1.2
    # 10s pacing overflow -> 0.5
    # Total penalty: 1.7 -> effective_score: 8.4 - 1.7 = 6.7 < 7.5
    critique = StrategistCritiqueContract.from_scores(
        hook_tension_score=8.4,
        info_density_score=8.4,
        value_delta_score=8.4,
        technical_precision_score=8.4,
        applied_weights=weights,
        approval_threshold=7.5,
        cliche_count=1,
        pacing_overflow_seconds=10.0,
        ungrounded_claims_count=0,
    )
    assert critique.weighted_score == 8.4
    assert critique.penalty_breakdown["cliche_penalty"] == 1.2
    assert critique.penalty_breakdown["pacing_penalty"] == 0.5
    assert critique.penalty_total == 1.7
    assert critique.effective_score == 6.7
    assert critique.total_loss == 3.3  # 10.0 - 6.7
    assert critique.approved is False
    # margin = 6.7 - 7.5 = -0.8 < 0 -> confidence < 0.5
    assert critique.publish_confidence < 0.5
    assert len(critique.failing_sections) >= 1


# ==============================================================================
# 3. API Serialization of Loss and Confidence Fields
# ==============================================================================


def test_api_generates_and_serializes_loss_and_confidence(phase5_env):
    """POST /scripts/generate exposes publish_confidence, total_loss, and effective_score in JSON."""
    test_client, _, _ = phase5_env

    resp = test_client.post(
        "/scripts/generate",
        json={"topic_id": "topic-phase5-confidence"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert "publish_confidence" in data
    assert "total_loss" in data
    assert "effective_score" in data
    assert "critique" in data

    critique = data["critique"]
    assert critique is not None
    assert "penalty_total" in critique
    assert "effective_score" in critique
    assert "total_loss" in critique
    assert "publish_confidence" in critique

    # In offline fallback, clean script has 0 penalties
    assert critique["penalty_total"] == 0.0
    assert critique["effective_score"] == critique["weighted_score"]
    assert math.isclose(
        critique["total_loss"], 10.0 - critique["effective_score"], abs_tol=1e-4
    )
    # Offline Education drafts are not evaluated, so they must not look publish-ready.
    assert critique["approved"] is False
    assert critique["publish_confidence"] < 0.5
