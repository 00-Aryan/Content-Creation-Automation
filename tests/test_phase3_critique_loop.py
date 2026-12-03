"""Unit and integration tests for Phase 3: Quantitative Critique & Gradient-Passing Loop."""

import json
from pathlib import Path
from typing import Any, Callable, Dict, Generator, List, Optional, Tuple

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
def phase3_env(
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
        id="topic-phase3-evals",
        title="Agent Evaluation Benchmarks in Production",
        url="https://local/phase3_evals",
        source="manual",
        published_at="2026-11-23T00:00:00Z",
        excerpt="Deterministic state machine harnesses for agent evaluations in production systems.",
        raw_text="Deterministic state machine harnesses reduce evaluation noise by 70% in production agent systems.",
        category=TopicCategory.PAPER,
        topic_tags=["evals", "mlops"],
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
        id="topic-phase3-evals",
        title="Agent Evaluation Benchmarks in Production",
        raw_context="Deterministic state machine harnesses reduce evaluation noise by 70%.",
        track_id="education",
        source_type="manual",
        status="pinned",
        tags=["evals", "mlops"],
    )


# ==============================================================================
# 1. First-Pass Approval: High Scores Exit at revision_count = 0
# ==============================================================================


def test_first_pass_approval_exits_at_zero_revisions():
    """Mocked Strategist returns scores above approval threshold -> loop exits at revision_count = 0."""
    plugin = EducationTrackPlugin()
    topic = _build_prod_topic()

    writer_calls = 0
    critique_calls = 0
    director_calls = 0

    def mock_runner(prompt: str, system: str, role: str = "") -> str:
        nonlocal writer_calls, critique_calls, director_calls
        if role == "strategist_critique":
            critique_calls += 1
            return json.dumps(
                {
                    "hook_tension_score": 8.5,
                    "info_density_score": 8.5,
                    "value_delta_score": 8.0,
                    "technical_precision_score": 9.0,
                    "sentiment_summary": "Strong hook and high technical clarity.",
                    "failing_sections": [],
                    "revision_instructions": "",
                }
            )
        elif role == "writer":
            writer_calls += 1
            return json.dumps(
                {
                    "hook_spoken": "Stop using LLM-as-a-judge without state bounds.",
                    "body_spoken": "Production benchmarks prove state machine harnesses cut variance by 70%.",
                    "call_to_action": "Comment EVALS for the benchmark suite.",
                    "estimated_duration_sec": 42,
                    "full_script": "Stop using LLM-as-a-judge without state bounds. State machine harnesses cut variance by 70%.",
                    "word_count": 60,
                    "key_takeaway": "Use state machine harnesses for deterministic agent evals.",
                }
            )
        elif role == "director":
            director_calls += 1
            return json.dumps(
                {
                    "visual_hook_overlay": "STOP FUZZY EVALS",
                    "scenes": [
                        {
                            "scene_number": 1,
                            "visual_cue": "Benchmark plot",
                            "spoken_line": "Stop using LLM-as-a-judge",
                            "sfx_cue": "riser",
                            "vocal_energy": "punchy",
                            "duration_sec": 3.5,
                        }
                    ],
                    "target_duration_sec": 42,
                }
            )
        else:
            # Strategist angle & hook
            return json.dumps(
                {
                    "pain_point": "Agent evals are noisy and unreliable.",
                    "common_belief": "Fuzzy LLM judges are enough.",
                    "contrarian_reality": "State machine harnesses reduce eval noise by 70%.",
                    "proof_hit": "SWE-bench production audits.",
                    "target_emotion": "revelation",
                    "hook": {
                        "context_lean": "If you evaluate agents,",
                        "scroll_stop_interjection": "stop using unconstrained judges.",
                        "contrarian_snapback": "State machine harnesses are the only reliable way.",
                    },
                }
            )

    result = plugin.execute_chain(topic, llm_runner=mock_runner)

    assert isinstance(result, CreativeChainResult)
    assert result.revision_count == 0
    assert result.critique is not None
    assert result.critique.approved is True
    assert result.critique.weighted_score >= 8.0
    assert writer_calls == 1
    assert critique_calls == 1
    assert director_calls == 1

    # Ensure 3-tuple unpacking backward compatibility
    strat, writer, director = result
    assert writer.hook_spoken == "Stop using LLM-as-a-judge without state bounds."
    assert len(director.scenes) == 1


# ==============================================================================
# 2. Rejection & Targeted Rewrite: Pass 2 Injects Gradient
# ==============================================================================


def test_rejection_and_targeted_rewrite_loop():
    """Strategist rejects Draft 1, Writer receives critique payload on Pass 2, Strategist approves Draft 2."""
    plugin = EducationTrackPlugin()
    topic = _build_prod_topic()

    writer_drafts: List[str] = []
    writer_captured_prompts: List[str] = []
    writer_captured_systems: List[str] = []
    critique_calls = 0

    def mock_runner(prompt: str, system: str, role: str = "") -> str:
        nonlocal critique_calls
        if role == "strategist_critique":
            critique_calls += 1
            if critique_calls == 1:
                # Reject Draft 1 on hook tension
                return json.dumps(
                    {
                        "hook_tension_score": 4.0,
                        "info_density_score": 8.0,
                        "value_delta_score": 8.0,
                        "technical_precision_score": 8.0,
                        "sentiment_summary": "Opening hook is generic and lacks tension.",
                        "failing_sections": [
                            {
                                "section": "hook",
                                "issue": "Opening hook is too generic and lacks scroll-stopping urgency.",
                                "concrete_fix": "Lead directly with the 70% evaluation variance trap in the first 2 seconds.",
                            }
                        ],
                        "revision_instructions": "Focus rewrite strictly on sharpening the opening hook.",
                    }
                )
            else:
                # Approve Draft 2
                return json.dumps(
                    {
                        "hook_tension_score": 9.0,
                        "info_density_score": 8.5,
                        "value_delta_score": 8.5,
                        "technical_precision_score": 9.0,
                        "sentiment_summary": "Hook is punchy and contrarian.",
                        "failing_sections": [],
                        "revision_instructions": "",
                    }
                )
        elif role == "writer":
            writer_captured_prompts.append(prompt)
            writer_captured_systems.append(system)
            draft_num = len(writer_drafts) + 1
            if draft_num == 1:
                script = "Agent evals are important in machine learning. Here is how you do them."
            else:
                script = "70% of production agent benchmarks fail because teams use fuzzy LLM judges. Here is the fix."
            writer_drafts.append(script)
            return json.dumps(
                {
                    "hook_spoken": script.split(".")[0],
                    "body_spoken": script,
                    "call_to_action": "Drop a comment with HARNESS.",
                    "estimated_duration_sec": 40,
                    "full_script": script,
                    "word_count": len(script.split()),
                    "key_takeaway": "Deterministic harnesses solve eval noise.",
                }
            )
        elif role == "director":
            return json.dumps(
                {
                    "visual_hook_overlay": "70% EVAL TRAP",
                    "scenes": [
                        {
                            "scene_number": 1,
                            "visual_cue": "Code diff",
                            "spoken_line": "70% of benchmarks fail",
                            "sfx_cue": "riser",
                            "vocal_energy": "high",
                            "duration_sec": 4.0,
                        }
                    ],
                    "target_duration_sec": 40,
                }
            )
        else:
            return json.dumps(
                {
                    "pain_point": "Noise in evals.",
                    "common_belief": "LLM judges work.",
                    "contrarian_reality": "Harnesses cut variance.",
                    "proof_hit": "Benchmark data.",
                    "target_emotion": "urgency",
                    "hook": {
                        "context_lean": "When evaluating agents,",
                        "scroll_stop_interjection": "pause your evals.",
                        "contrarian_snapback": "You are measuring noise.",
                    },
                }
            )

    result = plugin.execute_chain(topic, llm_runner=mock_runner)

    # 1. Loop executed exactly 1 revision pass
    assert result.revision_count == 1
    assert len(writer_drafts) == 2
    assert critique_calls == 2

    # 2. Final critique is approved
    assert result.critique is not None
    assert result.critique.approved is True
    assert result.critique.hook_tension_score == 9.0

    # 3. Pass 2 Writer received the exact critique payload and revision directive
    pass2_prompt = writer_captured_prompts[1]
    pass2_system = writer_captured_systems[1]
    assert "Opening hook is too generic" in pass2_prompt or "HOOK" in pass2_prompt
    assert (
        "70% evaluation variance trap" in pass2_prompt
        or "sharpening the opening hook" in pass2_prompt
    )
    assert "LAYER: QUANTITATIVE STRATEGIST CRITIQUE" in pass2_system
    assert "Hook Tension: 4.0/10" in pass2_system

    # 4. Director received the approved Pass 2 script
    strat, writer, director = result
    assert "70% of production agent benchmarks fail" in writer.full_script


# ==============================================================================
# 3. Max-Revision Cap: Bounded Termination at max_revisions
# ==============================================================================


def test_max_revision_cap_terminates_cleanly():
    """Mocked Strategist rejects every draft -> loop terminates at max_revisions without infinite loop."""
    plugin = EducationTrackPlugin()
    topic = _build_prod_topic()

    critique_scores = [5.0, 6.2, 5.8]
    critique_idx = 0
    writer_calls = 0

    def mock_runner(prompt: str, system: str, role: str = "") -> str:
        nonlocal critique_idx, writer_calls
        if role == "strategist_critique":
            score = critique_scores[min(critique_idx, len(critique_scores) - 1)]
            critique_idx += 1
            return json.dumps(
                {
                    "hook_tension_score": score,
                    "info_density_score": score,
                    "value_delta_score": score,
                    "technical_precision_score": score,
                    "sentiment_summary": f"Draft audit round {critique_idx}: below standards.",
                    "failing_sections": [
                        {
                            "section": "core_insight",
                            "issue": "Technical mechanism lacks depth.",
                            "concrete_fix": "Add concrete state transitions.",
                        }
                    ],
                    "revision_instructions": "Deepen technical precision.",
                }
            )
        elif role == "writer":
            writer_calls += 1
            return json.dumps(
                {
                    "hook_spoken": f"Hook attempt {writer_calls}",
                    "body_spoken": f"Body content attempt {writer_calls}",
                    "call_to_action": "CTA",
                    "estimated_duration_sec": 40,
                    "full_script": f"Hook attempt {writer_calls}. Body content attempt {writer_calls}. CTA",
                    "word_count": 30,
                    "key_takeaway": "Takeaway",
                }
            )
        elif role == "director":
            return json.dumps(
                {
                    "visual_hook_overlay": "BENCHMARKS",
                    "scenes": [
                        {
                            "scene_number": 1,
                            "visual_cue": "Diagram",
                            "spoken_line": "Line",
                            "sfx_cue": "riser",
                            "vocal_energy": "high",
                            "duration_sec": 3.0,
                        }
                    ],
                    "target_duration_sec": 40,
                }
            )
        else:
            return json.dumps(
                {
                    "pain_point": "P",
                    "common_belief": "B",
                    "contrarian_reality": "R",
                    "proof_hit": "H",
                    "target_emotion": "revelation",
                    "hook": {
                        "context_lean": "L",
                        "scroll_stop_interjection": "I",
                        "contrarian_snapback": "S",
                    },
                }
            )

    result = plugin.execute_chain(topic, llm_runner=mock_runner, max_revisions=2)

    # Terminates at max_revisions=2
    assert result.revision_count == 2
    assert writer_calls == 3  # Draft 0, Draft 1, Draft 2
    assert result.critique is not None
    assert result.critique.approved is False
    # Preserves highest-scoring draft (6.2 from Round 2)
    assert result.critique.weighted_score == 6.2
    assert "attempt 2" in result.writer.full_script


# ==============================================================================
# 4. Slider Steering: Weight Adjustments Steer Approval Outcome
# ==============================================================================


def test_slider_steering_flips_approval():
    """Changing EvaluationWeightsContract sliders flips approved on the same raw scores."""
    plugin = EducationTrackPlugin()
    topic = _build_prod_topic()

    # Raw scores: Hook=9.0, Info=8.0, Value=8.0, Tech=5.0
    def mock_critique_runner(prompt: str, system: str, role: str = "") -> str:
        if role == "strategist_critique":
            return json.dumps(
                {
                    "hook_tension_score": 9.0,
                    "info_density_score": 8.0,
                    "value_delta_score": 8.0,
                    "technical_precision_score": 5.0,
                    "sentiment_summary": "Strong hook, moderate technical precision.",
                    "failing_sections": [
                        {
                            "section": "proof",
                            "issue": "Technical proof is low.",
                            "concrete_fix": "Add formal state proofs.",
                        }
                    ],
                    "revision_instructions": "Strengthen technical precision.",
                }
            )
        elif role == "writer":
            return json.dumps(
                {
                    "hook_spoken": "Hook",
                    "body_spoken": "Body",
                    "call_to_action": "CTA",
                    "estimated_duration_sec": 40,
                    "full_script": "Hook. Body. CTA",
                    "word_count": 30,
                    "key_takeaway": "Takeaway",
                }
            )
        elif role == "director":
            return json.dumps(
                {
                    "visual_hook_overlay": "V",
                    "scenes": [
                        {
                            "scene_number": 1,
                            "visual_cue": "C",
                            "spoken_line": "L",
                            "sfx_cue": "S",
                            "vocal_energy": "E",
                            "duration_sec": 3.0,
                        }
                    ],
                    "target_duration_sec": 40,
                }
            )
        else:
            return json.dumps(
                {
                    "pain_point": "P",
                    "common_belief": "B",
                    "contrarian_reality": "R",
                    "proof_hit": "H",
                    "target_emotion": "revelation",
                    "hook": {
                        "context_lean": "L",
                        "scroll_stop_interjection": "I",
                        "contrarian_snapback": "S",
                    },
                }
            )

    # Case A: Default weights (0.30, 0.25, 0.25, 0.20)
    # Dot product = 9*0.3 + 8*0.25 + 8*0.25 + 5*0.2 = 2.7 + 2.0 + 2.0 + 1.0 = 7.7 >= 7.5 -> Approved
    res_default = plugin.execute_chain(
        topic,
        llm_runner=mock_critique_runner,
        weights=EvaluationWeightsContract(
            hook_tension=0.30,
            info_density=0.25,
            value_delta=0.25,
            technical_precision=0.20,
        ),
    )
    assert res_default.revision_count == 0
    assert res_default.critique is not None
    assert res_default.critique.approved is True
    assert res_default.critique.weighted_score == 7.7

    # Case B: Heavy technical precision slider (0.10, 0.10, 0.10, 0.70)
    # Dot product = 9*0.1 + 8*0.1 + 8*0.1 + 5*0.7 = 0.9 + 0.8 + 0.8 + 3.5 = 6.0 < 7.5 -> Rejected
    res_tech_heavy = plugin.execute_chain(
        topic,
        llm_runner=mock_critique_runner,
        weights=EvaluationWeightsContract(
            hook_tension=0.10,
            info_density=0.10,
            value_delta=0.10,
            technical_precision=0.70,
        ),
        max_revisions=1,
    )
    assert res_tech_heavy.revision_count == 1
    assert res_tech_heavy.critique is not None
    assert res_tech_heavy.critique.approved is False
    assert res_tech_heavy.critique.weighted_score == 6.0


# ==============================================================================
# 5. API Serialization: POST /scripts/generate Returns Critique and Revisions
# ==============================================================================


def test_api_generate_script_serializes_critique_and_revision_count(
    phase3_env: Tuple[TestClient, ServiceClient, ApplicationContext],
):
    """POST /scripts/generate cleanly surfaces critique metrics and revision_count."""
    test_client, client, ctx = phase3_env

    response = test_client.post(
        "/scripts/generate",
        json={
            "topic_id": "topic-phase3-evals",
            "plugin_id": "ai_engineering",
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert data["topic_id"] == "topic-phase3-evals"
    assert "critique" in data
    assert "revision_count" in data
    assert isinstance(data["revision_count"], int)

    critique = data["critique"]
    assert critique is not None
    assert "weighted_score" in critique
    assert "approved" in critique
    assert "failing_sections" in critique
    assert isinstance(critique["weighted_score"], (int, float))
    assert isinstance(critique["approved"], bool)
    assert isinstance(critique["failing_sections"], list)
    assert critique["approval_threshold"] == 7.5
