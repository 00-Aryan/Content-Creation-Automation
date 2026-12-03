"""Comprehensive test suite for Stages 3-7 LangGraph service wiring,
Stage 3A creative chain (Strategist -> Writer -> Director), and ScriptEvaluator quality & groundedness.
"""

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from streamlit.testing.v1 import AppTest

from content_creation.application.context import ApplicationContext
from content_creation.evaluation.script_evaluator import (
    ScriptEvaluationMetrics,
    ScriptEvaluator,
    check_forbidden_carousel_ctas,
    compute_groundedness_overlap,
    evaluate_script,
)
from content_creation.models.topic import TopicCategory, TopicItem, TopicStatus
from content_creation.tracks.base import ProductionTopic
from content_creation.tracks.education.models import (
    DirectorCueSheet,
    StrategistOutput,
    WriterOutput,
)
from content_creation.tracks.education.plugin import EducationTrackPlugin
from content_creation.ui.services.client import (
    ServiceClient,
    get_context,
    get_notification_db,
    get_sse_infrastructure,
)
from content_creation.workflow.workflow_action_executor import WorkflowActionExecutor


@pytest.fixture(autouse=True)
def setup_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Isolate workspace and clear Streamlit cache resources."""
    get_context.clear()
    get_notification_db.clear()
    get_sse_infrastructure.clear()
    monkeypatch.setenv("CONTENT_FACTORY_ROOT", str(tmp_path))
    (tmp_path / "data").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "staged").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "scored").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "briefs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "storyboards").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "manifests").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "scripts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "thumbnails").mkdir(parents=True, exist_ok=True)
    yield tmp_path
    get_context.clear()
    get_notification_db.clear()
    get_sse_infrastructure.clear()


# ============================================================================
# 1. Script Groundedness & Quality Evaluation Tests
# ============================================================================


def test_check_forbidden_carousel_ctas() -> None:
    """Verify regex detection of forbidden carousel swipe/scroll CTAs."""
    # Forbidden patterns
    has_bad1, matches1 = check_forbidden_carousel_ctas(
        "Swipe through the carousel for benchmarks."
    )
    assert has_bad1 is True
    assert len(matches1) >= 1

    has_bad2, matches2 = check_forbidden_carousel_ctas("Swipe left for the next slide.")
    assert has_bad2 is True

    has_bad3, matches3 = check_forbidden_carousel_ctas(
        "See next slide for implementation code."
    )
    assert has_bad3 is True

    # Valid video CTA
    has_bad_clean, matches_clean = check_forbidden_carousel_ctas(
        "Drop a comment with your take and follow for daily ML insights."
    )
    assert has_bad_clean is False
    assert len(matches_clean) == 0


def test_deterministic_script_metrics_computation() -> None:
    """Verify word count, speaking seconds, sentence pacing, and latency."""
    script_text = (
        "Attention ML engineers. Stop writing monolithic inference code. "
        "In production, modular pipelines cut latency by 50 percent through decoupled caching. "
        "Drop a comment with your thoughts and save this video for later."
    )
    source_text = (
        "Monolithic inference pipelines create severe bottlenecks. "
        "Decoupled caching architectures reduce latency by 50 percent in production machine learning."
    )

    metrics = evaluate_script(
        script_text=script_text,
        source_text=source_text,
        cta_text="Save this video for later.",
        claims=["Decoupled caching reduces latency by 50 percent."],
    )

    assert isinstance(metrics, ScriptEvaluationMetrics)
    assert metrics.word_count == len(script_text.split())
    assert metrics.estimated_speaking_seconds > 0.0
    assert metrics.opening_sentence_length_words == 3  # "Attention ML engineers"
    assert metrics.average_sentence_length_words > 0.0
    assert metrics.has_forbidden_carousel_cta is False
    assert metrics.overlap_score > 0.15
    assert metrics.claims_supported_ratio == 1.0
    assert metrics.groundedness_passed is True
    assert metrics.latency_ms >= 0.0

    # Ensure serializable dict matches
    d = metrics.to_dict()
    assert d["groundedness_passed"] is True
    assert "latency_ms" in d


def test_groundedness_fails_on_forbidden_cta() -> None:
    """Groundedness fails immediately if carousel swipe copy is present."""
    script_text = "Learn transformers. Swipe through the carousel for the diagram."
    source_text = "Transformers are neural network models."
    metrics = evaluate_script(script_text=script_text, source_text=source_text)
    assert metrics.has_forbidden_carousel_cta is True
    assert metrics.groundedness_passed is False


def test_on_demand_llm_faithfulness_fallback_without_api_key() -> None:
    """On-demand LLM check gracefully falls back when running offline or failing without crashing."""
    with patch(
        "content_creation.inference.InferenceManager",
        side_effect=ValueError("No API key"),
    ):
        evaluator = ScriptEvaluator(api_key=None)
        score, rationale = evaluator.evaluate_faithfulness_llm(
            script_text="Transformers use attention.",
            source_text="Attention is all you need.",
        )
        assert score == 1.0
        assert "deterministic" in rationale.lower() or "source" in rationale.lower()


def test_on_demand_llm_faithfulness_with_mock_llm() -> None:
    """On-demand LLM check parses response when inference succeeds."""
    mock_mgr = MagicMock()
    mock_res = MagicMock()
    mock_res.success = True
    mock_res.text = json.dumps(
        {
            "faithfulness_score": 0.95,
            "rationale": "Strong grounding in attention mechanism.",
        }
    )
    mock_mgr.generate.return_value = mock_res

    with patch("content_creation.inference.InferenceManager", return_value=mock_mgr):
        evaluator = ScriptEvaluator(api_key="mock_key")
        score, rationale = evaluator.evaluate_faithfulness_llm(
            script_text="Transformers use attention.",
            source_text="Attention is all you need.",
        )
        assert score == 0.95
        assert "attention mechanism" in rationale


# ============================================================================
# 2. Stage 3A Strategist -> Writer -> Director Script Chain Tests
# ============================================================================


def test_writer_output_cta_sanitization() -> None:
    """WriterOutput validates and strips carousel copy into video-native CTA."""
    writer = WriterOutput(
        hook_spoken="Opening hook.",
        body_spoken="Technical breakdown.",
        call_to_action="Swipe through the carousel for more.",
        estimated_duration_sec=40,
        full_script="Opening hook. Technical breakdown.",
        word_count=5,
        key_takeaway="Key insight.",
    )
    assert "swipe" not in writer.call_to_action.lower()
    assert "carousel" not in writer.call_to_action.lower()


def test_education_track_creative_chain_execution() -> None:
    """Verify EducationTrackPlugin runs Strategist -> Writer -> Director progression."""
    plugin = EducationTrackPlugin()
    topic = ProductionTopic(
        id="topic-edu-creative-chain",
        title="Attention Mechanism in Transformers",
        raw_context="Self-attention allows transformers to process sequences in parallel with O(n^2) complexity.",
        track_id="education",
        source_type="manual",
        status="pinned",
        tags=["ml", "transformers"],
    )

    strat, writer, director = plugin.execute_chain(topic)

    # 1. Strategist
    assert isinstance(strat, StrategistOutput)
    assert len(strat.pain_point) > 0
    assert len(strat.common_belief) > 0
    assert len(strat.contrarian_reality) > 0
    assert len(strat.proof_hit) > 0
    assert strat.hook.context_lean != ""
    assert strat.hook.scroll_stop_interjection != ""
    assert strat.hook.contrarian_snapback != ""

    # 2. Writer
    assert isinstance(writer, WriterOutput)
    assert len(writer.hook_spoken) > 0
    assert len(writer.body_spoken) > 0
    assert "swipe" not in writer.call_to_action.lower()
    assert writer.estimated_duration_sec in range(25, 76)
    assert writer.word_count > 0

    # 3. Director
    assert isinstance(director, DirectorCueSheet)
    assert len(director.visual_hook_overlay.split()) <= 6
    assert len(director.scenes) >= 3
    for scene in director.scenes:
        assert scene.visual_cue != ""
        assert scene.spoken_line != ""
        assert scene.sfx_cue != ""
        assert scene.vocal_energy != ""

    # Viral Reel Studio export contract
    vrs_payload = director.to_viral_reel_studio(topic.title)
    assert vrs_payload["title"] == topic.title
    assert vrs_payload["visual_hook"] == director.visual_hook_overlay
    assert len(vrs_payload["scenes"]) == len(director.scenes)


def test_service_client_execute_creative_chain(tmp_path: Path) -> None:
    """ServiceClient exposes execute_creative_chain for pinned topic."""
    ctx = ApplicationContext.create(tmp_path)
    client = ServiceClient(ctx=ctx)
    topic_id = "topic-client-chain"

    topic_item = TopicItem(
        id=topic_id,
        title="Decoupled LangGraph Pipelines",
        url="https://example.com/langgraph",
        source="manual",
        published_at="2026-11-22T00:00:00Z",
        author="engineer",
        raw_text="Production LangGraph pipelines decouple execution state with SqliteSaver checkpointers.",
        category=TopicCategory.CONCEPT,
        status=TopicStatus.STAGED,
    )
    (tmp_path / "data" / "staged" / f"{topic_id}.json").write_text(
        topic_item.model_dump_json(indent=2), encoding="utf-8"
    )

    timed_res = client.execute_creative_chain(topic_id)
    strat, writer, director = timed_res.result
    assert isinstance(strat, StrategistOutput)
    assert isinstance(writer, WriterOutput)
    assert isinstance(director, DirectorCueSheet)


# ============================================================================
# 3. Stages 3-7 LangGraph Wiring through Workflow & Service Layer
# ============================================================================


def test_workflow_action_executor_langgraph_wire(tmp_path: Path) -> None:
    """Verify run_production_graph and resume_production_graph via WorkflowActionExecutor."""
    ctx = ApplicationContext.create(tmp_path)
    executor = WorkflowActionExecutor()
    topic_id = "topic-executor-graph"

    topic_item = TopicItem(
        id=topic_id,
        title="Decoupled Pipeline Architectures",
        url="https://example.com/arch",
        source="manual",
        published_at="2026-11-22T00:00:00Z",
        author="engineer",
        raw_text="Study on decoupling pipeline stages using typed contracts and checkpointers.",
        category=TopicCategory.CONCEPT,
        status=TopicStatus.STAGED,
    )
    (tmp_path / "data" / "staged" / f"{topic_id}.json").write_text(
        topic_item.model_dump_json(indent=2), encoding="utf-8"
    )

    db_path = tmp_path / "data" / "test_checkpoints.sqlite"

    # 1. Run production graph -> hits Stage 5 approval gate (interrupted)
    res = executor.execute(
        ctx,
        "run_production_graph",
        "graph",
        topic_id,
        {"checkpoint_db": str(db_path), "active_formats": ["short_video"]},
    )
    assert res.success is True
    assert res.affected_artifacts.get("interrupted") == "True"

    # 2. Resume Stage 5 approval gate -> runs fan-out to Stage 7 review gate (interrupted)
    res_resume5 = executor.execute(
        ctx,
        "resume_production_graph",
        "graph",
        topic_id,
        {"checkpoint_db": str(db_path), "decision": {"action": "approve"}},
    )
    assert res_resume5.success is True
    assert res_resume5.affected_artifacts.get("interrupted") == "True"

    # 3. Resume Stage 7 review gate -> completes workflow (not interrupted)
    res_resume7 = executor.execute(
        ctx,
        "resume_production_graph",
        "graph",
        topic_id,
        {"checkpoint_db": str(db_path), "decision": {"action": "approve"}},
    )
    assert res_resume7.success is True
    assert res_resume7.affected_artifacts.get("interrupted") == "False"
    assert res_resume7.affected_artifacts.get("current_stage") == "complete"


def test_service_client_langgraph_methods(tmp_path: Path) -> None:
    """ServiceClient run_production_graph, resume_production_graph, and get_production_graph_state."""
    ctx = ApplicationContext.create(tmp_path)
    client = ServiceClient(ctx=ctx)
    topic_id = "topic-client-graph"

    topic_item = TopicItem(
        id=topic_id,
        title="Asynchronous Checkpointing",
        url="https://example.com/checkpoint",
        source="manual",
        published_at="2026-11-22T00:00:00Z",
        author="engineer",
        raw_text="Checkpoints enable durable resume and loopbacks in agent workflows.",
        category=TopicCategory.CONCEPT,
        status=TopicStatus.STAGED,
    )
    (tmp_path / "data" / "staged" / f"{topic_id}.json").write_text(
        topic_item.model_dump_json(indent=2), encoding="utf-8"
    )

    db_path = tmp_path / "data" / "client_checkpoints.sqlite"

    # Run graph
    timed = client.run_production_graph(topic_id, checkpoint_db=db_path)
    assert "__interrupt__" in timed.result

    # Inspect state without running
    state_vals = client.get_production_graph_state(topic_id, checkpoint_db=db_path)
    assert state_vals.get("topic_id") == topic_id
    assert state_vals.get("brief") is not None
    assert state_vals.get("storyboard") is not None

    # Resume Stage 5
    timed_res5 = client.resume_production_graph(
        topic_id, {"action": "approve"}, checkpoint_db=db_path
    )
    assert "__interrupt__" in timed_res5.result

    # Resume Stage 7
    timed_res7 = client.resume_production_graph(
        topic_id, {"action": "approve"}, checkpoint_db=db_path
    )
    assert timed_res7.result.get("current_stage") == "complete"


def test_stage7_revision_immutability(tmp_path: Path) -> None:
    """Verify Stage 7 revision records ReviewHistoryEntryContract without mutating on-disk JSON files."""
    ctx = ApplicationContext.create(tmp_path)
    client = ServiceClient(ctx=ctx)
    topic_id = "topic-immutability"

    # Pre-seed on-disk script JSON file with fixed timestamp and content
    scripts_dir = tmp_path / "data" / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    orig_script_json = {
        "topic_id": topic_id,
        "format": "short_video",
        "hook": "Original script hook",
        "script_sections": ["Section 1"],
        "cta": "Video CTA",
        "claims_used": ["Claim 1"],
        "source_links": [],
        "review_status": "draft",
        "generated_at": "2026-11-22T12:00:00Z",
    }
    script_path = scripts_dir / f"{topic_id}.json"
    script_path.write_text(json.dumps(orig_script_json), encoding="utf-8")
    orig_content = script_path.read_text(encoding="utf-8")

    db_path = tmp_path / "data" / "immutability_checkpoints.sqlite"
    client.run_production_graph(topic_id, checkpoint_db=db_path)
    client.resume_production_graph(
        topic_id, {"action": "approve"}, checkpoint_db=db_path
    )

    # Request revision at Stage 7
    res = client.resume_production_graph(
        topic_id,
        {"action": "revise", "notes": "Please punch up the hook pace"},
        checkpoint_db=db_path,
    )
    # Workflow loops back to Stage 5 storyboard
    assert res.result.get("current_stage") == "stage5_storyboard"

    # Verify on-disk file was NEVER mutated
    assert script_path.read_text(encoding="utf-8") == orig_content


# ============================================================================
# 4. UI Evaluation Expander & Operations Summary Tests
# ============================================================================


def test_asset_workshop_renders_evaluation_expander(tmp_path: Path) -> None:
    """Verify 5_asset_workshop.py renders script evaluation metrics without crash."""
    topic_id = "topic-eval-ui"
    (tmp_path / "data" / "scored").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "briefs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "manifests").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "scripts").mkdir(parents=True, exist_ok=True)

    scored_dict = {
        "id": topic_id,
        "title": "Script Evaluation UI Topic",
        "url": "https://example.com/eval",
        "source": "manual",
        "published_at": "2026-11-22T00:00:00Z",
        "author": "creator",
        "raw_text": "Evaluating script quality and groundedness in Streamlit UI.",
        "category": "concept",
        "status": "scored",
        "priority_score": 92.0,
    }
    (tmp_path / "data" / "scored" / f"{topic_id}.json").write_text(
        json.dumps(scored_dict), encoding="utf-8"
    )

    brief_dict = {
        "topic_id": topic_id,
        "source_url": "https://example.com/eval",
        "why_it_matters": "Crucial for reliable content production.",
        "plain_english_summary": ["Point 1", "Point 2", "Point 3"],
        "student_takeaway": "Reliable testing matters.",
        "analogy": "Safety net for acrobats.",
        "limitation": "Requires thorough test design.",
        "audience_fit": "Students",
        "recommended_formats": ["script"],
        "review_status": "approved",
        "generated_at": "2026-11-22T00:00:00Z",
    }
    (tmp_path / "data" / "briefs" / f"{topic_id}.json").write_text(
        json.dumps(brief_dict), encoding="utf-8"
    )

    manifest_dict = {
        "topic_id": topic_id,
        "topic_title": "Script Evaluation UI Topic",
        "source_url": "https://example.com/eval",
        "overall_status": "partial",
        "ready_for_planner": True,
        "blocking_reasons": [],
        "assets": {
            "script": {
                "path": f"data/scripts/{topic_id}.json",
                "status": "draft",
                "generated_at": "2026-11-22T00:00:00Z",
            },
        },
        "generated_at": "2026-11-22T00:00:00Z",
    }
    (tmp_path / "data" / "manifests" / f"{topic_id}.json").write_text(
        json.dumps(manifest_dict), encoding="utf-8"
    )

    script_dict = {
        "topic_id": topic_id,
        "format": "short_video",
        "hook": "Attention ML students. Automated tests catch subtle bugs before release.",
        "script_sections": [
            "In production machine learning, untested code causes silent failures.",
            "Always enforce domain contracts and typed reducers.",
        ],
        "cta": "Drop a comment with your take and follow for daily ML tutorials.",
        "claims_used": ["Point 1"],
        "source_links": ["https://example.com/eval"],
        "review_status": "draft",
        "generated_at": "2026-11-22T00:00:00Z",
    }
    (tmp_path / "data" / "scripts" / f"{topic_id}.json").write_text(
        json.dumps(script_dict), encoding="utf-8"
    )

    at = AppTest.from_file(
        "src/content_creation/ui/pages/5_asset_workshop.py", default_timeout=15
    )
    at.run()
    assert len(at.exception) == 0, f"Page crashed with: {at.exception}"

    # Verify script evaluation metrics render
    expanders = [e.label for e in at.expander]
    assert any("Script Quality & Groundedness Evaluation" in lbl for lbl in expanders)


def test_operations_dashboard_renders_script_quality_engine_summary() -> None:
    """Verify 6_operations_dashboard.py renders script quality engine metrics."""
    at = AppTest.from_file(
        "src/content_creation/ui/pages/6_operations_dashboard.py", default_timeout=15
    )
    at.run()
    assert len(at.exception) == 0, f"Page crashed with: {at.exception}"

    metrics_labels = [m.label for m in at.metric]
    assert any("Engine Status" in lbl for lbl in metrics_labels)
    assert any("Target Speaking Duration" in lbl for lbl in metrics_labels)
    assert any("Carousel CTA Filter" in lbl for lbl in metrics_labels)
