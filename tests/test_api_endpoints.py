"""Integration and unit tests for Content Creation Automation FastAPI service layer."""

import json
from pathlib import Path
from typing import Generator, Tuple
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from content_creation.api.app import create_app
from content_creation.api.dependencies import get_service_client
from content_creation.application.context import ApplicationContext
from content_creation.contracts.score import RubricBreakdown, TopicScoreContract
from content_creation.contracts.topic import TopicItemContract
from content_creation.models.topic import (
    ScoredTopicItem,
    TopicCategory,
    TopicItem,
    TopicStatus,
)
from content_creation.shared.enums import ReviewStatus
from content_creation.tracks.base import ProductionTopic
from content_creation.tracks.education.models import (
    DirectorCueSheet,
    DirectorScene,
    StrategistOutput,
    WriterOutput,
)
from content_creation.ui.services.client import ServiceClient


@pytest.fixture
def api_test_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Tuple[TestClient, ServiceClient, ApplicationContext], None, None]:
    """Provide an isolated FastAPI TestClient with file and SQLite storage bounded to tmp_path."""
    (tmp_path / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("CONTENT_FACTORY_ROOT", str(tmp_path))
    monkeypatch.setenv(
        "CONTENT_FACTORY_DB_PATH", str(tmp_path / "data" / "content_factory.db")
    )
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    ctx = ApplicationContext.create(base_dir=tmp_path)

    # Seed an educational topic in storage
    topic_item = ScoredTopicItem(
        id="api_ml_pipeline",
        title="Decoupled Pipeline Architectures in Production ML",
        url="https://arxiv.org/abs/2611.12345",
        source="arxiv",
        published_at="2026-11-22T00:00:00Z",
        excerpt="Decoupled caching architectures reduce latency by 50 percent in production machine learning.",
        raw_text="Decoupled caching architectures reduce latency by 50 percent in production machine learning systems.",
        category=TopicCategory.PAPER,
        topic_tags=["ml", "architecture"],
        status=TopicStatus.SCORED,
        priority_score=88.0,
    )
    ctx.storage.save_scored(topic_item)

    from content_creation.contracts.evidence import (
        EvidenceBundleContract,
        EvidenceItemContract,
    )

    bundle = EvidenceBundleContract(
        topic_id="api_ml_pipeline",
        canonical_url="https://arxiv.org/abs/2611.12345",
        items=[
            EvidenceItemContract(
                evidence_id="ev_api_1",
                source_type="arxiv_abstract",
                title="Decoupled ML Systems",
                snippet="Decoupled caching reduces inference latency by 50%.",
                angle_tag="primary_source",
            ),
        ],
    )
    ctx.storage.save_evidence_bundle(bundle)

    client = ServiceClient(ctx=ctx)
    app = create_app()
    app.dependency_overrides[get_service_client] = lambda: client

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client, client, ctx


# ============================================================================
# 1. Health and Error Handling Tests
# ============================================================================


def test_health_endpoint(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify /health returns 200, healthy status, service name, and timestamp."""
    test_client, _, _ = api_test_env
    response = test_client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "content-creation-api"
    assert data["version"] == "0.1.0"
    assert "timestamp" in data
    assert data["clipper_available"] is True


def test_error_handling_unhandled_traceback_sanitization(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify that internal errors return clean sanitized JSON without leaking raw Python tracebacks."""
    test_client, client, _ = api_test_env

    # Cause an internal error in workflow run
    with patch.object(
        client,
        "run_production_graph",
        side_effect=Exception("Database lock acquisition failure"),
    ):
        resp = test_client.post("/workflow/run", json={"topic_id": "api_ml_pipeline"})
        assert resp.status_code == 400
        data = resp.json()
        assert "error_type" in data
        assert "Traceback" not in data["detail"]
        assert "Database lock" in data["detail"]


def test_workflow_state_404_for_unknown_thread(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify GET /workflow/state/{thread_id} returns 404 for non-existent thread."""
    test_client, _, _ = api_test_env
    resp = test_client.get("/workflow/state/unknown_thread_99999")
    assert resp.status_code == 404
    data = resp.json()
    assert data["error_type"] in ("http_error", "not_found")
    assert "No workflow checkpoint found" in data["detail"]


def test_workflow_run_validation_error(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify POST /workflow/run returns 422 for malformed request body."""
    test_client, _, _ = api_test_env
    resp = test_client.post("/workflow/run", json={"invalid_field": 123})
    assert resp.status_code == 422
    data = resp.json()
    assert data["error_type"] == "validation_error"


# ============================================================================
# 2. Stages 3–7 LangGraph Execution, Interrupt, and Resume via API
# ============================================================================


def test_workflow_run_interrupt_and_resume_progression(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify complete Stages 3-7 lifecycle: run -> interrupt(stage5) -> resume -> interrupt(stage7) -> resume(stage8)."""
    test_client, client, ctx = api_test_env
    topic_id = "api_ml_pipeline"
    thread_id = f"topic_{topic_id}"
    ckpt_db = str(ctx.base_dir / "data" / "langgraph_checkpoints.sqlite")

    # Step 1: Run graph from start to Stage 5 Gate
    run_resp = test_client.post(
        "/workflow/run",
        json={
            "topic_id": topic_id,
            "active_formats": ["short_video"],
            "checkpoint_db": ckpt_db,
        },
    )
    assert run_resp.status_code == 200
    run_data = run_resp.json()
    assert run_data["topic_id"] == topic_id
    assert run_data["interrupted"] is True
    assert run_data["current_stage"] in ("stage5_storyboard", "stage5_gate")
    assert run_data["pending_interrupt"] is not None
    assert run_data["pending_interrupt"].get("gate") == "stage5_approval"

    # Step 2: Inspect state via GET /workflow/state/{thread_id}
    state_resp = test_client.get(f"/workflow/state/{thread_id}")
    assert state_resp.status_code == 200
    state_data = state_resp.json()
    assert state_data["thread_id"] == thread_id
    assert state_data["topic_id"] == topic_id
    assert state_data["is_interrupted"] is True
    assert state_data["current_stage"] in ("stage5_storyboard", "stage5_gate")
    assert state_data["pending_interrupt"].get("gate") == "stage5_approval"

    # Also verify without "topic_" prefix resolves correctly
    alt_state_resp = test_client.get(f"/workflow/state/{topic_id}")
    assert alt_state_resp.status_code == 200
    assert alt_state_resp.json()["topic_id"] == topic_id

    # Step 3: Resume Stage 5 with approval -> pauses at Stage 7 Review Gate
    resume1_resp = test_client.post(
        "/workflow/resume",
        json={
            "topic_id": topic_id,
            "decision": {"approved": True},
            "checkpoint_db": ckpt_db,
        },
    )
    assert resume1_resp.status_code == 200
    resume1_data = resume1_resp.json()
    assert resume1_data["interrupted"] is True
    assert resume1_data["current_stage"] in (
        "stage6_collected",
        "stage6_assets",
        "stage7_gate",
        "stage7_review",
    )
    assert resume1_data["pending_interrupt"].get("gate") == "stage7_review"

    # Step 4: Resume Stage 7 with final approval -> completes to Stage 8 prep
    resume2_resp = test_client.post(
        "/workflow/resume",
        json={
            "topic_id": topic_id,
            "decision": {"action": "approve"},
            "checkpoint_db": ckpt_db,
        },
    )
    assert resume2_resp.status_code == 200
    resume2_data = resume2_resp.json()
    assert resume2_data["interrupted"] is False
    assert resume2_data["current_stage"] == "complete"
    assert resume2_data["manifest_ready"] is True
    assert resume2_data["review_history_count"] >= 1

    # Step 5: Final state inspection confirms immutable review verdict and manifest readiness
    final_state_resp = test_client.get(f"/workflow/state/{thread_id}")
    assert final_state_resp.status_code == 200
    final_data = final_state_resp.json()
    assert final_data["is_interrupted"] is False
    assert final_data["manifest_ready"] is True
    assert final_data["review_verdict"] == "approved"
    assert "short_video" in final_data["generated_asset_types"]


# ============================================================================
# 3. Script Generation & Quality Evaluation Tests
# ============================================================================


def test_script_generation_endpoint(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify POST /scripts/generate executes creative chain and returns video-native script."""
    test_client, client, _ = api_test_env
    topic_id = "api_ml_pipeline"

    resp = test_client.post("/scripts/generate", json={"topic_id": topic_id})
    assert resp.status_code == 200
    data = resp.json()

    assert data["topic_id"] == topic_id
    assert len(data["hook"]) > 0
    assert len(data["script_text"]) > 0
    assert data["estimated_duration_sec"] > 0
    assert data["scenes_count"] >= 3
    assert len(data["opening_visual_hook"]) > 0
    assert data["word_count"] > 0

    # Guarantee video-native CTA without carousel swipe references
    cta_lower = data["cta"].lower()
    assert "swipe" not in cta_lower
    assert "carousel" not in cta_lower
    assert "next slide" not in cta_lower


def test_script_evaluation_endpoint_deterministic(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify POST /scripts/evaluate returns pacing metrics and groundedness."""
    test_client, _, _ = api_test_env

    # 1. Valid video script evaluation
    req_body = {
        "script_text": (
            "Stop building monolithic ML pipelines. "
            "In production, modular architectures cut latency by 50 percent through decoupled caching. "
            "Save this video for your next project."
        ),
        "source_text": (
            "Decoupled caching architectures cut latency by 50 percent in production machine learning."
        ),
        "cta_text": "Save this video for your next project.",
        "claims": ["Modular architectures cut latency by 50 percent."],
    }
    resp = test_client.post("/scripts/evaluate", json=req_body)
    assert resp.status_code == 200
    data = resp.json()
    assert data["word_count"] > 10
    assert data["estimated_speaking_seconds"] > 0.0
    assert data["opening_sentence_length_words"] == 5
    assert data["has_forbidden_carousel_cta"] is False
    assert data["groundedness_passed"] is True
    assert data["overlap_score"] > 0.10
    assert data["latency_ms"] >= 0.0


def test_script_evaluation_fails_on_forbidden_carousel_cta(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify POST /scripts/evaluate immediately flags and fails scripts with carousel swipe copy."""
    test_client, _, _ = api_test_env
    req_body = {
        "script_text": "Learn production transformers. Swipe through the carousel for the full diagram.",
        "source_text": "Transformers in production.",
    }
    resp = test_client.post("/scripts/evaluate", json=req_body)
    assert resp.status_code == 200
    data = resp.json()
    assert data["has_forbidden_carousel_cta"] is True
    assert data["groundedness_passed"] is False
    assert any("swipe" in m.lower() for m in data["forbidden_cta_matches"])


def test_script_evaluation_with_mock_llm_faithfulness(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify POST /scripts/evaluate includes LLM faithfulness score when use_llm=True."""
    test_client, _, _ = api_test_env

    mock_mgr = MagicMock()
    mock_res = MagicMock()
    mock_res.success = True
    mock_res.text = json.dumps(
        {"faithfulness_score": 0.96, "rationale": "High technical accuracy."}
    )
    mock_mgr.generate.return_value = mock_res

    with patch("content_creation.inference.InferenceManager", return_value=mock_mgr):
        req_body = {
            "script_text": "Decoupled caching reduces ML latency by 50 percent.",
            "source_text": "Decoupled caching architectures reduce latency by 50 percent.",
            "use_llm": True,
        }
        resp = test_client.post("/scripts/evaluate", json=req_body)
        assert resp.status_code == 200
        data = resp.json()
        assert data["llm_faithfulness_score"] == 0.96
        assert "technical accuracy" in data["llm_faithfulness_rationale"].lower()


# ============================================================================
# 4. Topic Ingestion & Selection Endpoints
# ============================================================================


def test_topics_listing_and_manual_creation(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify GET /topics and POST /topics/manual create and return deduplicated topics."""
    test_client, _, _ = api_test_env

    # 1. List initial seeded topics
    list_resp = test_client.get("/topics")
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) >= 1
    assert any(it["id"] == "api_ml_pipeline" for it in items)

    # 2. Ingest a manual topic
    manual_body = {
        "title": "Attention Heads in Transformer Models",
        "raw_text": "Multi-head self-attention enables neural networks to attend to disparate representation subspaces.",
        "url": "https://arxiv.org/abs/1706.03762",
        "category": "paper",
    }
    create_resp = test_client.post("/topics/manual", json=manual_body)
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["title"] == "Attention Heads in Transformer Models"
    assert created["source"] == "manual"
    assert created["category"] == "paper"

    # 3. Select single topic (max_selected = 1)
    sel_resp = test_client.post("/topics/select", json={"topic_id": created["id"]})
    assert sel_resp.status_code == 200
    sel_data = sel_resp.json()
    assert sel_data["selected_topic_id"] == created["id"]
    assert sel_data["max_selected"] == 1


def test_topics_fetch_returns_cors_and_topics_even_if_collect_fails(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify POST /topics/fetch includes CORS headers and still returns stored topics if collection raises."""
    test_client, client, _ = api_test_env

    with patch.object(
        client, "collect_topics", side_effect=RuntimeError("Upstream RSS timeout")
    ):
        resp = test_client.post(
            "/topics/fetch?strategy=education",
            headers={"Origin": "https://content-creation-automation.vercel.app"},
        )
    assert resp.status_code == 200
    assert "access-control-allow-origin" in resp.headers
    items = resp.json()
    assert any(it["id"] == "api_ml_pipeline" for it in items)


def test_topics_list_ranks_ready_before_weak_and_supports_q_and_limit(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify GET /topics?strategy=education ranks ready picks first, filters via q, and honors limit."""
    test_client, _, ctx = api_test_env

    weak_item = TopicItem(
        id="weak_press_release",
        title="Lab appoints a new executive officer",
        url="https://example.com/officer",
        source="openai",
        published_at="2026-12-10T00:00:00Z",
        raw_text="Company leadership announcement for communications.",
        excerpt="Company leadership announcement for communications.",
        category=TopicCategory.NEWS,
        status=TopicStatus.STAGED,
    )
    ready_openai = TopicItem(
        id="ready_openai_eval",
        title="How speculative decoding cuts LLM latency by 2.4x",
        url="https://openai.com/index/speculative-decoding",
        source="openai",
        published_at="2026-12-11T00:00:00Z",
        raw_text="Speculative decoding runs a small draft model to verify token chunks and cuts latency by 2.4x.",
        excerpt="Speculative decoding runs a small draft model to verify token chunks and cuts latency by 2.4x.",
        category=TopicCategory.NEWS,
        status=TopicStatus.STAGED,
    )
    ctx.storage.save_staged(weak_item)
    ctx.storage.save_staged(ready_openai)

    ranked = test_client.get("/topics?strategy=education&limit=2").json()
    assert len(ranked) == 2
    assert all(it["teachability"] == "ready" for it in ranked)
    assert {it["source"] for it in ranked} == {"arxiv", "openai"}

    searched = test_client.get(
        "/topics?strategy=education&q=speculative&limit=5"
    ).json()
    assert [it["id"] for it in searched] == ["ready_openai_eval"]


def test_build_run_telemetry_aggregates_stage_tokens_and_cost() -> None:
    """Verify _build_run_telemetry computes cost from config/models.yaml and flags unlisted models."""
    from types import SimpleNamespace

    from content_creation.api.routes.scripts import _build_run_telemetry
    from content_creation.inference.models_config import load_models_config

    cfg = load_models_config()
    deep_model = cfg.tiers["deep_thinking"].primary_model
    fast_model = cfg.tiers["fast_execution"].primary_model

    fake_result = SimpleNamespace(
        duration_seconds=4.2,
        used_fallback=False,
        telemetry={
            "research_duration_seconds": 0.35,
            "total_duration_seconds": 4.55,
            "stages": [
                {
                    "role": "strategist",
                    "task_type": "strategist_generation",
                    "provider": "gemini",
                    "model": deep_model,
                    "prompt_tokens": 1000,
                    "completion_tokens": 200,
                    "total_tokens": 1200,
                    "tokens_estimated": False,
                    "duration_seconds": 1.8,
                    "retries": 0,
                    "cached": False,
                },
                {
                    "role": "director",
                    "task_type": "director_generation",
                    "provider": "gemini",
                    "model": fast_model,
                    "prompt_tokens": 2000,
                    "completion_tokens": 500,
                    "total_tokens": 2500,
                    "tokens_estimated": False,
                    "duration_seconds": 2.4,
                    "retries": 1,
                    "cached": False,
                },
            ],
        },
    )

    summary = _build_run_telemetry(
        result=fake_result,
        topic_budget=25000,
        research_status="attached",
        has_critique=True,
    )
    expected_cost = round(
        (1.0 * cfg.tiers["deep_thinking"].cost_per_1k_prompt_usd)
        + (0.2 * cfg.tiers["deep_thinking"].cost_per_1k_completion_usd)
        + (2.0 * cfg.tiers["fast_execution"].cost_per_1k_prompt_usd)
        + (0.5 * cfg.tiers["fast_execution"].cost_per_1k_completion_usd),
        6,
    )
    assert summary.total_prompt_tokens == 3000
    assert summary.total_completion_tokens == 700
    assert summary.total_tokens == 3700
    assert summary.tokens_estimated is False
    assert summary.cost_known is True
    assert summary.est_cost_usd == pytest.approx(expected_cost, rel=1e-6)
    assert summary.total_duration_seconds == 4.55
    assert [s.role for s in summary.stages] == ["research", "strategist", "director"]
    assert "Evidence research" in summary.tools_used
    assert "Tiered LLM chain" in summary.tools_used
    assert "Strategist critique & verifier" in summary.tools_used

    # Unlisted model should mark cost_known=False instead of guessing a rate
    unlisted_result = SimpleNamespace(
        duration_seconds=1.0,
        used_fallback=False,
        telemetry={
            "research_duration_seconds": 0.0,
            "total_duration_seconds": 1.0,
            "stages": [
                {
                    "role": "writer",
                    "task_type": "writer_generation",
                    "provider": "custom",
                    "model": "unlisted-model-v1",
                    "prompt_tokens": 500,
                    "completion_tokens": 100,
                    "total_tokens": 600,
                    "tokens_estimated": False,
                    "duration_seconds": 1.0,
                    "retries": 0,
                    "cached": False,
                }
            ],
        },
    )
    unlisted_summary = _build_run_telemetry(
        result=unlisted_result,
        topic_budget=25000,
        research_status="offline_skipped",
        has_critique=False,
    )
    assert unlisted_summary.cost_known is False
    assert unlisted_summary.est_cost_usd == 0.0


# ============================================================================
# 5. Evidence Sources and Quality Gate API Tests
# ============================================================================


def test_script_generation_with_evidence_sources_and_quality_gate(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify POST /scripts/generate returns evidence_sources and quality_gate summary."""
    test_client, client, ctx = api_test_env

    from content_creation.contracts.evidence import (
        EvidenceBundleContract,
        EvidenceItemContract,
    )

    # Attach evidence bundle to storage
    bundle = EvidenceBundleContract(
        topic_id="api_ml_pipeline",
        canonical_url="https://arxiv.org/abs/2611.12345",
        items=[
            EvidenceItemContract(
                evidence_id="ev_api_1",
                source_type="arxiv_abstract",
                title="Decoupled ML Systems",
                snippet="Decoupled caching reduces inference latency by 50%.",
                angle_tag="primary_source",
            ),
        ],
    )
    ctx.storage.save_evidence_bundle(bundle)

    resp = test_client.post("/scripts/generate", json={"topic_id": "api_ml_pipeline"})
    assert resp.status_code == 200
    data = resp.json()

    # Evidence sources returned
    assert "evidence_sources" in data
    assert len(data["evidence_sources"]) == 1
    assert data["evidence_sources"][0]["evidence_id"] == "ev_api_1"
    assert data["evidence_sources"][0]["title"] == "Decoupled ML Systems"
    assert "Decoupled caching" in data["evidence_sources"][0]["snippet"]

    # Quality gate summary returned
    assert "quality_gate" in data
    assert data["quality_gate"] is not None
    assert data["quality_gate"]["passed"] is True
    assert data["quality_gate"]["duration_seconds"] > 0
    assert data["quality_gate"]["pacing_status"] in ("Good", "Too Fast", "Too Slow")
    assert len(data["quality_gate"]["cliche_warnings"]) == 0

    # Telemetry summary returned
    assert "telemetry" in data
    assert data["telemetry"] is not None
    assert data["telemetry"]["topic_token_budget"] == 25000
    assert data["telemetry"]["total_duration_seconds"] >= 0.0
    assert len(data["telemetry"]["stages"]) >= 1
    assert "Deterministic quality gate" in data["telemetry"]["tools_used"]


def test_script_evaluation_returns_quality_gate_summary_and_cliche_warnings(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify POST /scripts/evaluate returns quality_gate summary with cliché detection."""
    test_client, _, _ = api_test_env
    req_body = {
        "script_text": (
            "Let us delve into this revolutionary, game-changing paradigm shift. "
            "In today's rapidly evolving artificial intelligence landscape, engineers struggle with inference latency. "
            "Comment below for the breakdown."
        ),
    }
    resp = test_client.post("/scripts/evaluate", json=req_body)
    assert resp.status_code == 200
    data = resp.json()

    assert "quality_gate" in data
    assert data["quality_gate"]["passed"] is False
    assert "delve" in data["quality_gate"]["cliche_warnings"]
    assert "revolutionary" in data["quality_gate"]["cliche_warnings"]
    assert "game-changer" in data["quality_gate"]["cliche_warnings"]


def test_script_generation_token_budget_exceeded_error_handling(
    api_test_env: Tuple[TestClient, ServiceClient, ApplicationContext],
) -> None:
    """Verify TokenBudgetExceededError cleanly maps to HTTP 429 with creator-friendly message."""
    test_client, _, _ = api_test_env

    from content_creation.inference.token_budget import TokenBudgetExceededError

    with patch(
        "content_creation.inference.token_budget.TokenBudgetGuard.check_budget",
        side_effect=TokenBudgetExceededError("Topic token budget ceiling reached"),
    ):
        resp = test_client.post(
            "/scripts/generate", json={"topic_id": "api_ml_pipeline"}
        )
        assert resp.status_code == 429
        data = resp.json()
        assert (
            "Daily/topic token limit reached for this run — you can still edit manually or finalize."
            in data["detail"]
        )


# ============================================================================
# 7. Cloud App Split (create_app include_clipper=False)
# ============================================================================


def test_create_app_default_mounts_clipper_router() -> None:
    """Verify the default app (used locally) still exposes the clipper routes."""
    app = create_app()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/clipper/jobs/does-not-exist")
    # Mounted: the clipper route itself returns a job-not-found 404.
    assert resp.status_code == 404
    assert "Clipper job" in resp.json()["detail"]


def test_create_app_include_clipper_false_omits_clipper_router() -> None:
    """Verify include_clipper=False never mounts (or imports) the clipper routes."""
    app = create_app(include_clipper=False)
    client = TestClient(app, raise_server_exceptions=False)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["clipper_available"] is False

    # Unmounted: FastAPI's own generic 404, not the clipper route's job-not-found 404.
    resp = client.get("/clipper/jobs/does-not-exist")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Not Found"


def test_app_cloud_module_matches_include_clipper_false() -> None:
    """Verify app_cloud.py's app is the no-clipper variant, for the free-tier deploy."""
    from content_creation.api.app_cloud import app as cloud_app

    client = TestClient(cloud_app, raise_server_exceptions=False)
    resp = client.get("/clipper/jobs/does-not-exist")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Not Found"

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["clipper_available"] is False
