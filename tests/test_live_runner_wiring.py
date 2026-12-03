"""Unit and integration tests for Stage 1.3: Live Tiered Runner Wiring and Fallback Transparency."""

import json
from pathlib import Path
from typing import Any, Dict, Generator, Tuple
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from content_creation.api.app import create_app
from content_creation.api.dependencies import get_service_client
from content_creation.application.context import ApplicationContext
from content_creation.contracts.agency import (
    DomainPluginContract,
    EvaluationWeightsContract,
)
from content_creation.inference.models import ProviderUnavailableError
from content_creation.inference.providers.base import InferenceResult
from content_creation.models.topic import ScoredTopicItem, TopicCategory, TopicStatus
from content_creation.tracks.education.models import (
    DirectorCueSheet,
    StrategistOutput,
    WriterOutput,
)
from content_creation.ui.services.client import (
    ServiceClient,
    TieredLLMRunner,
    build_tiered_llm_runner,
)
from tests.education_replies import strategist_payload, verifier_reply, with_ledger

# ==============================================================================
# Test Fixtures
# ==============================================================================


@pytest.fixture
def mock_managers() -> Tuple[MagicMock, MagicMock]:
    """Provide mock deep and fast InferenceManagers returning valid role JSON."""
    deep_mgr = MagicMock()
    fast_mgr = MagicMock()

    strategist_json = (
        '{"pain_point": "Engineers struggle with ML serving latency.", '
        '"common_belief": "Most assume scaling GPUs is the only fix.", '
        '"contrarian_reality": "Speculative decoding cuts latency by 60% on existing hardware.", '
        '"proof_hit": "Production benchmarks prove 2.8x speedup.", '
        '"target_emotion": "revelation", '
        '"hook": {"context_lean": "If you are deploying LLMs in production,", '
        '"scroll_stop_interjection": "pause and look at your latency budget.", '
        '"contrarian_snapback": "Throwing more GPUs at slow inference is the wrong approach."}}'
    )

    writer_json = (
        '{"hook_spoken": "If you are deploying LLMs in production, pause and look at your latency budget.", '
        '"body_spoken": "Throwing more GPUs at slow inference is the wrong approach. Speculative decoding cuts latency by 60 percent.", '
        '"call_to_action": "Drop a comment with CODE to get the benchmark repo.", '
        '"estimated_duration_sec": 42, '
        '"full_script": "If you are deploying LLMs in production, pause. Speculative decoding cuts latency by 60 percent.", '
        '"word_count": 65, '
        '"key_takeaway": "Use speculative decoding for 2.8x lower latency without hardware upgrades."}'
    )

    director_json = (
        '{"visual_hook_overlay": "STOP OVERPAYING FOR GPUS", '
        '"scenes": ['
        '{"scene_number": 1, "visual_cue": "Architecture diagram", "spoken_line": "If you are deploying LLMs,", '
        '"sfx_cue": "digital riser", "vocal_energy": "punchy / high", "duration_sec": 3.5}'
        "], "
        '"target_duration_sec": 42}'
    )

    # AI Engineering contract: a source-backed angle, a claim ledger, and a Verifier reply.
    strategist_json = json.dumps(
        {**strategist_payload("latency by 60 percent"), **json.loads(strategist_json)}
    )
    writer_data = json.loads(writer_json)
    writer_data["call_to_action"] = "Save this before your next deploy."
    writer_json = json.dumps(writer_data)
    writer_json = with_ledger(writer_json)

    def deep_generate(
        prompt: str, task_type: str = "general", **kwargs: Any
    ) -> InferenceResult:
        if "writer" in task_type:
            text = writer_json
        elif "verifier" in task_type:
            text = verifier_reply(json.loads(writer_json)["full_script"])
        else:
            text = strategist_json
        return InferenceResult(
            text=text,
            provider="mock_deep",
            model="gemini-2.5-pro",
            retries=0,
            duration_seconds=0.1,
            success=True,
        )

    def fast_generate(
        prompt: str, task_type: str = "general", **kwargs: Any
    ) -> InferenceResult:
        return InferenceResult(
            text=director_json,
            provider="mock_fast",
            model="gemini-2.5-flash",
            retries=0,
            duration_seconds=0.05,
            success=True,
        )

    deep_mgr.generate.side_effect = deep_generate
    fast_mgr.generate.side_effect = fast_generate
    return deep_mgr, fast_mgr


@pytest.fixture
def service_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Tuple[ServiceClient, ApplicationContext], None, None]:
    """Isolated environment with seeded scored topic."""
    (tmp_path / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("CONTENT_FACTORY_ROOT", str(tmp_path))
    monkeypatch.setenv(
        "CONTENT_FACTORY_DB_PATH", str(tmp_path / "data" / "content_factory.db")
    )
    ctx = ApplicationContext.create(base_dir=tmp_path)

    topic_item = ScoredTopicItem(
        id="topic-tiered-live",
        title="Speculative Decoding in Production LLMs",
        url="https://arxiv.org/abs/2611.54321",
        source="arxiv",
        published_at="2026-11-22T00:00:00Z",
        excerpt="Speculative decoding cuts latency by 60 percent in production machine learning.",
        raw_text="Speculative decoding architectures reduce latency by 60 percent in production machine learning systems.",
        category=TopicCategory.PAPER,
        topic_tags=["ml", "architecture", "inference"],
        status=TopicStatus.SCORED,
        priority_score=92.0,
    )
    ctx.storage.save_scored(topic_item)
    client = ServiceClient(ctx=ctx)
    yield client, ctx


@pytest.fixture
def api_env(
    service_env: Tuple[ServiceClient, ApplicationContext],
) -> Generator[Tuple[TestClient, ServiceClient, ApplicationContext], None, None]:
    """Isolated FastAPI TestClient utilizing service_env."""
    client, ctx = service_env
    app = create_app()
    app.dependency_overrides[get_service_client] = lambda: client
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client, client, ctx


# ==============================================================================
# 1. Tiered Live LLM Runner Construction & Routing
# ==============================================================================


def test_build_tiered_llm_runner_offline(monkeypatch: pytest.MonkeyPatch):
    """When no API key is present, build_tiered_llm_runner returns clean offline fallback metadata."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    runner = build_tiered_llm_runner()
    assert runner.used_fallback is True
    assert runner.fallback_reason == "offline_no_api_key"
    assert runner.is_available is False
    assert bool(runner) is False

    # Tuple unpacking behavior
    runner_fn, used_fallback, fallback_reason = build_tiered_llm_runner()
    assert runner_fn is None
    assert used_fallback is True
    assert fallback_reason == "offline_no_api_key"


def test_build_tiered_llm_runner_routes_by_tier(
    mock_managers: Tuple[MagicMock, MagicMock],
):
    """Strategist & Writer route to deep_thinking tier, Director routes to fast_execution tier."""
    deep_mgr, fast_mgr = mock_managers
    runner = build_tiered_llm_runner(deep_manager=deep_mgr, fast_manager=fast_mgr)

    assert runner.used_fallback is False
    assert runner.fallback_reason is None
    assert runner.is_available is True
    assert bool(runner) is True

    # 1. Role: Strategist -> deep_thinking
    res_strat = runner("user prompt", "system prompt", role="strategist")
    assert "Engineers struggle" in res_strat
    assert deep_mgr.generate.call_count == 1
    assert deep_mgr.generate.call_args.kwargs["task_type"] == "strategist_generation"

    # 2. Role: Writer -> deep_thinking
    res_writer = runner("user prompt", "system prompt", role="writer")
    assert "Speculative decoding cuts latency" in res_writer
    assert deep_mgr.generate.call_count == 2
    assert deep_mgr.generate.call_args.kwargs["task_type"] == "writer_generation"

    # 3. Role: Director -> fast_execution
    res_director = runner("user prompt", "system prompt", role="director")
    assert "STOP OVERPAYING FOR GPUS" in res_director
    assert fast_mgr.generate.call_count == 1
    assert fast_mgr.generate.call_args.kwargs["task_type"] == "director_generation"

    # 4. Implicit role resolution via system_instruction
    director_sys = "# Role: Creative Director (Education Track)\nOutput cue sheet"
    res_implicit_director = runner("user prompt", director_sys)
    assert fast_mgr.generate.call_count == 2
    assert fast_mgr.generate.call_args.kwargs["task_type"] == "director_generation"


# ==============================================================================
# 2. ServiceClient.execute_creative_chain with Tiered Runner
# ==============================================================================


def test_service_client_execute_creative_chain_with_live_runner(
    service_env: Tuple[ServiceClient, ApplicationContext],
    mock_managers: Tuple[MagicMock, MagicMock],
):
    """ServiceClient.execute_creative_chain invokes tiered runner with domain plugin and weights, returning used_fallback=False."""
    client, ctx = service_env
    deep_mgr, fast_mgr = mock_managers
    runner = build_tiered_llm_runner(deep_manager=deep_mgr, fast_manager=fast_mgr)

    custom_weights = EvaluationWeightsContract(
        hook_tension=0.40,
        info_density=0.20,
        value_delta=0.20,
        technical_precision=0.20,
    )

    result = client.execute_creative_chain(
        topic_id="topic-tiered-live",
        llm_runner=runner,
        plugin_id="ai_engineering",
        weights=custom_weights,
        operator_instruction="Emphasize inference cost savings",
    )

    assert result.used_fallback is False
    assert result.fallback_reason is None
    assert result.plugin_id == "ai_engineering"
    assert result.duration_seconds > 0.0

    # Deep tier: Strategist, Writer, Verifier, critique, and one critique repair
    # (this mock returns no critique scores, so the draft is marked unevaluated).
    assert deep_mgr.generate.call_count == 5
    assert fast_mgr.generate.call_count == 1  # Director

    strat, writer, director = result.result
    assert isinstance(strat, StrategistOutput)
    assert isinstance(writer, WriterOutput)
    assert isinstance(director, DirectorCueSheet)
    assert "Speculative decoding" in writer.full_script


def test_service_client_execute_creative_chain_offline_fallback(
    service_env: Tuple[ServiceClient, ApplicationContext],
    monkeypatch: pytest.MonkeyPatch,
):
    """When no API key is present, execute_creative_chain falls back cleanly and sets used_fallback=True."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    client, ctx = service_env

    result = client.execute_creative_chain(
        topic_id="topic-tiered-live",
        plugin_id="ai_engineering",
    )

    assert result.used_fallback is True
    assert result.fallback_reason == "offline_no_api_key"
    assert result.plugin_id == "ai_engineering"
    assert result.duration_seconds > 0.0

    strat, writer, director = result.result
    assert isinstance(strat, StrategistOutput)
    assert isinstance(writer, WriterOutput)
    assert isinstance(director, DirectorCueSheet)


def test_service_client_execute_creative_chain_live_failure_fallback(
    service_env: Tuple[ServiceClient, ApplicationContext],
):
    """Live Education failure asks for a retry instead of presenting a template script."""
    client, ctx = service_env

    failing_mgr = MagicMock()
    failing_mgr.generate.return_value = InferenceResult(
        text="",
        provider="mock_failing",
        model="gemini-2.5-pro",
        retries=0,
        duration_seconds=0.1,
        success=False,
        error="QuotaExceeded: 429 Resource exhausted",
    )

    runner = build_tiered_llm_runner(deep_manager=failing_mgr, fast_manager=failing_mgr)

    with pytest.raises(ProviderUnavailableError, match="Try again"):
        client.execute_creative_chain(
            topic_id="topic-tiered-live",
            llm_runner=runner,
            plugin_id="ai_engineering",
        )


# ==============================================================================
# 3. POST /scripts/generate Endpoint Wiring & Transparency
# ==============================================================================


def test_api_generate_script_with_plugin_and_weights(
    api_env: Tuple[TestClient, ServiceClient, ApplicationContext],
    monkeypatch: pytest.MonkeyPatch,
):
    """POST /scripts/generate accepts plugin_id and weights, returning transparent fallback metadata."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    test_client, client, ctx = api_env

    req_payload = {
        "topic_id": "topic-tiered-live",
        "plugin_id": "ai_engineering",
        "weights": {
            "hook_tension": 0.40,
            "info_density": 0.20,
            "value_delta": 0.20,
            "technical_precision": 0.20,
        },
        "instruction": "Make the hook contrarian for senior engineers",
    }

    resp = test_client.post("/scripts/generate", json=req_payload)
    assert resp.status_code == 200
    data = resp.json()

    assert data["topic_id"] == "topic-tiered-live"
    assert data["plugin_id"] == "ai_engineering"
    assert data["used_fallback"] is True
    assert data["fallback_reason"] == "offline_no_api_key"
    assert len(data["hook"]) > 0
    assert len(data["script_text"]) > 0
    assert data["quality_gate"] is not None


def test_api_generate_script_passes_operator_instruction(
    api_env: Tuple[TestClient, ServiceClient, ApplicationContext],
    mock_managers: Tuple[MagicMock, MagicMock],
):
    """POST /scripts/generate passes instruction through creative chain to overlay prompt."""
    test_client, client, ctx = api_env
    deep_mgr, fast_mgr = mock_managers
    live_runner = build_tiered_llm_runner(deep_manager=deep_mgr, fast_manager=fast_mgr)

    with patch(
        "content_creation.ui.services.client.build_tiered_llm_runner",
        return_value=live_runner,
    ):
        req_payload = {
            "topic_id": "topic-tiered-live",
            "plugin_id": "ai_engineering",
            "instruction": "Emphasize speculative decoding token verification latency",
        }

        resp = test_client.post("/scripts/generate", json=req_payload)
        assert resp.status_code == 200
        data = resp.json()

        assert data["used_fallback"] is False
        assert data["fallback_reason"] is None
        assert data["plugin_id"] == "ai_engineering"

        # Verify that deep_mgr received the operator instruction in the prompt overlay
        first_call_prompt = deep_mgr.generate.call_args_list[0].kwargs["prompt"]
        assert "LAYER: OPERATOR INSTRUCTION OVERLAY" in first_call_prompt
        assert (
            "Emphasize speculative decoding token verification latency"
            in first_call_prompt
        )


def test_api_generate_script_invalid_plugin_id(
    api_env: Tuple[TestClient, ServiceClient, ApplicationContext],
):
    """Invalid plugin_id returns HTTP 400 without raw python tracebacks."""
    test_client, client, ctx = api_env

    req_payload = {
        "topic_id": "topic-tiered-live",
        "plugin_id": "unknown_niche_plugin_xyz",
    }

    resp = test_client.post("/scripts/generate", json=req_payload)
    assert resp.status_code == 400
    data = resp.json()

    assert "Invalid plugin_id 'unknown_niche_plugin_xyz'" in data["detail"]
    assert "Available plugins:" in data["detail"]
    assert "Traceback" not in data["detail"]
    assert "File " not in data["detail"]


def test_api_generate_script_invalid_weights(
    api_env: Tuple[TestClient, ServiceClient, ApplicationContext],
):
    """Invalid weights slider parameters return clean 422 validation error."""
    test_client, client, ctx = api_env

    req_payload = {
        "topic_id": "topic-tiered-live",
        "plugin_id": "ai_engineering",
        "weights": {
            "hook_tension": -0.5,  # Invalid: negative weight
        },
    }

    resp = test_client.post("/scripts/generate", json=req_payload)
    assert resp.status_code == 422
    assert "Traceback" not in resp.text
