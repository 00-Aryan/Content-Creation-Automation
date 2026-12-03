"""Unit and integration tests for Phase 2: Domain-Injection & Auto-Research Binding."""

from pathlib import Path
from typing import Generator, Tuple
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from content_creation.api.app import create_app
from content_creation.api.dependencies import get_service_client
from content_creation.application.context import ApplicationContext
from content_creation.application.research_service import ResearchService
from content_creation.contracts.evidence import (
    EvidenceBundleContract,
    EvidenceItemContract,
)
from content_creation.models.topic import ScoredTopicItem, TopicCategory, TopicStatus
from content_creation.research.research_engine import ResearchEngine
from content_creation.research.search_adapter import MockSearchAdapter, SearchResult
from content_creation.tracks.education.models import (
    DirectorCueSheet,
    StrategistOutput,
    WriterOutput,
)
from content_creation.ui.services.client import ServiceClient


@pytest.fixture
def phase2_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Tuple[TestClient, ServiceClient, ApplicationContext], None, None]:
    """Isolated environment with seeded custom topic."""
    (tmp_path / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("CONTENT_FACTORY_ROOT", str(tmp_path))
    monkeypatch.setenv(
        "CONTENT_FACTORY_DB_PATH", str(tmp_path / "data" / "content_factory.db")
    )
    ctx = ApplicationContext.create(base_dir=tmp_path)

    # Seed a custom topic without attached evidence
    custom_topic = ScoredTopicItem(
        id="custom_agent_evals",
        title="Evaluating LLM Agents with Bounded State Machine Harnesses",
        url="https://local/custom_agent_evals",
        source="manual",
        published_at="2026-11-23T00:00:00Z",
        excerpt="Evaluating autonomous LLM agents requires deterministic state machine harnesses rather than fuzzy scoring.",
        raw_text="Evaluating autonomous LLM agents requires deterministic state machine harnesses rather than fuzzy scoring in production environments.",
        category=TopicCategory.PAPER,
        topic_tags=["evals", "agents"],
        status=TopicStatus.SCORED,
        priority_score=94.0,
    )
    ctx.storage.save_scored(custom_topic)

    client = ServiceClient(ctx=ctx)
    app = create_app()
    app.dependency_overrides[get_service_client] = lambda: client

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client, client, ctx


# ==============================================================================
# 1. Custom Topic Auto-Research Trigger & Evidence Binding
# ==============================================================================


def test_custom_topic_triggers_auto_research_binding(
    phase2_env: Tuple[TestClient, ServiceClient, ApplicationContext],
):
    """Custom topic with no prior evidence triggers ResearchService, binds EvidenceBundleContract, and passes evidence_id context."""
    test_client, client, ctx = phase2_env
    topic_id = "custom_agent_evals"

    # Verify no evidence bundle attached initially
    assert ctx.storage.get_evidence_bundle(topic_id) is None

    mock_search = MockSearchAdapter(
        default_factory=lambda q, n: [
            SearchResult(
                title="Agent Evaluation Benchmark",
                url="https://arxiv.org/abs/2611.99999",
                snippet="Finite state harnesses reduce agent eval variance by 75% on SWE-bench.",
            )
        ]
    )
    mock_engine = ResearchEngine(search_adapter=mock_search)
    mock_research_svc = ResearchService(research_engine=mock_engine)

    # Execute creative chain with injected mock research service
    captured_systems = {}

    def spy_runner(prompt: str, system: str, role: str = "") -> str:
        captured_systems[role] = system
        if "Strategist Tension & Hook:" in prompt:
            return (
                '{"hook_spoken": "Hook with benchmark facts", "body_spoken": "Body", '
                '"call_to_action": "CTA", "estimated_duration_sec": 40, '
                '"full_script": "Full script", "word_count": 50, "key_takeaway": "Takeaway"}'
            )
        elif "Writer Script & CTA:" in prompt:
            return (
                '{"visual_hook_overlay": "STOP FAILING EVALS", "scenes": ['
                '{"scene_number": 1, "visual_cue": "Benchmark chart", "spoken_line": "Line", '
                '"sfx_cue": "whoosh", "vocal_energy": "punchy", "duration_sec": 4.0}'
                '], "target_duration_sec": 40}'
            )
        else:
            return (
                '{"pain_point": "P", "common_belief": "B", "contrarian_reality": "R", '
                '"proof_hit": "Hit", "target_emotion": "revelation", '
                '"hook": {"context_lean": "L", "scroll_stop_interjection": "I", "contrarian_snapback": "S"}}'
            )

    original_ensure = client.ensure_evidence_bundle

    def _ensure_with_mock(**kwargs):
        kwargs["research_service"] = mock_research_svc
        return original_ensure(**kwargs)

    with patch.object(client, "ensure_evidence_bundle", side_effect=_ensure_with_mock):
        result = client.execute_creative_chain(
            topic_id=topic_id,
            llm_runner=spy_runner,
            plugin_id="ai_engineering",
        )

    # 1. Evidence bundle is now persisted in storage
    saved_bundle = ctx.storage.get_evidence_bundle(topic_id)
    assert saved_bundle is not None
    assert len(saved_bundle.items) >= 1
    assert any("Finite state harnesses" in item.snippet for item in saved_bundle.items)

    # 2. Result status reflects attached evidence
    assert result.research_status == "attached"

    # 3. Evidence was injected into the role prompts (Writer and Strategist system prompts)
    assert any(
        item.evidence_id in captured_systems.get("writer", "")
        for item in saved_bundle.items
    )
    assert any(
        item.evidence_id in captured_systems.get("strategist", "")
        for item in saved_bundle.items
    )

    # 4. Fallback execution also cleanly injects citations into writer script
    fallback_result = client.execute_creative_chain(
        topic_id=topic_id,
        llm_runner=None,
        plugin_id="ai_engineering",
        disable_live_runner=True,
    )
    _, fallback_writer, _ = fallback_result.result
    assert any(
        item.evidence_id in fallback_writer.full_script for item in saved_bundle.items
    )


# ==============================================================================
# 2. Subsequent Calls Reuse Attached Evidence Without Re-Fetching
# ==============================================================================


def test_subsequent_calls_reuse_attached_evidence(
    phase2_env: Tuple[TestClient, ServiceClient, ApplicationContext],
):
    """Subsequent requests reuse existing EvidenceBundleContract without calling ResearchService."""
    test_client, client, ctx = phase2_env
    topic_id = "custom_agent_evals"

    # Pre-attach an evidence bundle
    pre_bundle = EvidenceBundleContract(
        topic_id=topic_id,
        canonical_url="https://local/custom_agent_evals",
        items=[
            EvidenceItemContract(
                evidence_id="ev_pre_attached_1",
                source_type="primary_source",
                title="Pre-attached Eval Paper",
                snippet="Pre-attached benchmark snippet for LLM agent evals.",
                angle_tag="primary_source",
            )
        ],
        is_enriched=True,
    )
    ctx.storage.save_evidence_bundle(pre_bundle)

    # Spy on ResearchService.enrich_topic to verify it is NEVER called
    with patch.object(ResearchService, "enrich_topic") as mock_enrich:
        # First call: Refine with AI
        resp = test_client.post(
            "/scripts/generate",
            json={
                "topic_id": topic_id,
                "instruction": "Make the hook punchier and contrarian",
                "current_script": "Current script text",
                "current_hook": "Current hook",
            },
        )
        assert resp.status_code == 200
        data = resp.json()

        # Verify ResearchService was NOT called
        mock_enrich.assert_not_called()

        # Verify evidence was returned from pre-attached bundle
        assert data["research_status"] == "attached"
        assert len(data["evidence_sources"]) == 1
        assert data["evidence_sources"][0]["evidence_id"] == "ev_pre_attached_1"
        assert data["evidence_sources"][0]["title"] == "Pre-attached Eval Paper"


# ==============================================================================
# 3. Offline / Failing ResearchService Degrades Cleanly
# ==============================================================================


def test_offline_failing_research_degrades_cleanly(
    phase2_env: Tuple[TestClient, ServiceClient, ApplicationContext],
):
    """Offline or failing ResearchService degrades without crashing POST /scripts/generate."""
    test_client, client, ctx = phase2_env
    topic_id = "custom_agent_evals"

    # Simulate network / search adapter failure
    with patch.object(
        ResearchService,
        "enrich_topic",
        side_effect=RuntimeError("DNS lookup failed: network offline"),
    ):
        resp = test_client.post(
            "/scripts/generate",
            json={"topic_id": topic_id, "plugin_id": "ai_engineering"},
        )

        assert resp.status_code == 200
        data = resp.json()

        # Clean graceful degradation
        assert data["topic_id"] == topic_id
        assert data["research_status"] == "offline_skipped"
        assert data["evidence_sources"] == []
        assert len(data["hook"]) > 0
        assert len(data["script_text"]) > 0


# ==============================================================================
# 4. Successful Research Populates evidence_sources in API Response
# ==============================================================================


def test_successful_research_populates_api_response_evidence_sources(
    phase2_env: Tuple[TestClient, ServiceClient, ApplicationContext],
):
    """When research succeeds, POST /scripts/generate cleanly includes populated evidence_sources."""
    test_client, client, ctx = phase2_env
    topic_id = "custom_agent_evals"

    mock_bundle = EvidenceBundleContract(
        topic_id=topic_id,
        canonical_url="https://local/custom_agent_evals",
        items=[
            EvidenceItemContract(
                evidence_id="ev_search_fast_1",
                source_type="web_search",
                title="Fast Execution Query Expansion",
                url="https://arxiv.org/abs/2611.11111",
                snippet="Fast execution query expansion extracts verified benchmarks in < 100ms.",
                angle_tag="primary_source",
            ),
            EvidenceItemContract(
                evidence_id="ev_search_fast_2",
                source_type="web_search",
                title="Agent Benchmark Harness",
                url="https://github.com/agents/evals",
                snippet="State transition logs guarantee reproducible agent benchmark scoring.",
                angle_tag="code_implementation",
            ),
        ],
        is_enriched=True,
    )

    with patch.object(ResearchService, "enrich_topic", return_value=mock_bundle):
        resp = test_client.post(
            "/scripts/generate",
            json={"topic_id": topic_id, "plugin_id": "ai_engineering"},
        )

        assert resp.status_code == 200
        data = resp.json()

        assert data["research_status"] == "attached"
        assert len(data["evidence_sources"]) == 2

        src1 = data["evidence_sources"][0]
        assert src1["evidence_id"] == "ev_search_fast_1"
        assert src1["title"] == "Fast Execution Query Expansion"
        assert "Fast execution query expansion" in src1["snippet"]

        src2 = data["evidence_sources"][1]
        assert src2["evidence_id"] == "ev_search_fast_2"
        assert src2["title"] == "Agent Benchmark Harness"
        assert "State transition logs" in src2["snippet"]
