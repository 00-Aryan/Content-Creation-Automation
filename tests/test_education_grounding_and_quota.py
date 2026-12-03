"""Education track grounding, Strategist-Writer revision, and 429 handling."""

import json
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from content_creation.api.app import create_app
from content_creation.api.dependencies import get_service_client
from content_creation.inference.models import (
    ErrorCategory,
    ProviderError,
    ProviderQuotaError,
    quota_error_message,
)
from content_creation.inference.providers.base import InferenceResult
from content_creation.tracks.base import ProductionTopic
from content_creation.tracks.education.domain_plugins import DomainPluginRegistry
from content_creation.tracks.education.plugin import (
    EducationTrackPlugin,
    verify_source_numbers,
)
from content_creation.ui.services.client import TieredLLMRunner
from tests.education_replies import strategist_reply, verifier_reply, with_ledger

SOURCE = "A demo app reduced median latency by 31% across 200 requests."
GOOD_BODY = " ".join(["Caching reuses the same prompt prefix."] * 17)


def _topic() -> ProductionTopic:
    return ProductionTopic(title="Prompt caching", raw_context=SOURCE, status="pinned")


def _writer(script: str) -> str:
    return with_ledger(
        json.dumps(
            {
                "hook_spoken": "Your prompt is doing repeat work.",
                "body_spoken": script,
                "call_to_action": "Save this video.",
                "estimated_duration_sec": 45,
                "full_script": script,
                "word_count": 1,
                "key_takeaway": "Reuse identical prefixes.",
            }
        )
    )


def test_verify_source_numbers_flags_drift_and_invented_multiples() -> None:
    assert verify_source_numbers("It cut latency by 31% in 200 requests.", SOURCE) == []
    assert verify_source_numbers("Over 30% faster and 3x cheaper.", SOURCE) == [
        "30%",
        "3x",
    ]
    assert verify_source_numbers("Step 1 is simple.", SOURCE) == []


@pytest.mark.parametrize(
    ("script", "source", "expected"),
    [
        ("Latency fell by thirty percent.", SOURCE, ["30 percent"]),
        ("Latency fell by thirty-one percent across two hundred requests.", SOURCE, []),
        ("Latency fell 31%.", "Latency fell by thirty one percent.", []),
        (
            "It handled two thousand five hundred requests.",
            "It handled 2,500 requests.",
            [],
        ),
        ("It is three times faster.", SOURCE, ["3 times"]),
        ("Send one request and read one token.", SOURCE, []),
        ("It improved by one percent.", SOURCE, ["1 percent"]),
    ],
)
def test_verify_source_numbers_handles_spelled_numbers(
    script: str, source: str, expected: list[str]
) -> None:
    assert verify_source_numbers(script, source) == expected


def test_strategist_rejects_ungrounded_number_and_writer_revises() -> None:
    plugin = DomainPluginRegistry().get("ai_engineering")
    writer_prompts: list[str] = []
    drafts = iter([f"{GOOD_BODY} It is 3x faster.", f"{GOOD_BODY} Latency fell 31%."])

    def runner(prompt: str, system: str, role: str = "") -> str:
        if role == "strategist":
            return strategist_reply(SOURCE)
        if role == "writer":
            writer_prompts.append(prompt)
            return _writer(next(drafts))
        if role == "verifier":
            return verifier_reply(prompt.split("<script>")[1].split("</script>")[0])
        if role == "strategist_critique":
            return json.dumps(
                {
                    "hook_tension_score": 9,
                    "info_density_score": 9,
                    "value_delta_score": 9,
                    "technical_precision_score": 9,
                    "sentiment_summary": "Strong",
                    "failing_sections": [],
                    "revision_instructions": "",
                }
            )
        return json.dumps(
            {
                "opening_visual_hook": "Terminal shows repeated prompt prefixes being reused",
                "total_duration_seconds": 8.0,
                "cues": [
                    {
                        "beat_index": 1,
                        "start_second": 0.0,
                        "end_second": 8.0,
                        "spoken_line": "Reuse it.",
                        "visual_type": "text_overlay",
                        "visual_description": "Prompt prefix highlighted on screen",
                        "on_screen_text": "Animated LLM chat interface with a spinning loading state",
                    }
                ],
            }
        )

    result = EducationTrackPlugin().execute_chain(
        _topic(), llm_runner=runner, domain_plugin=plugin
    )

    assert result.revision_count == 1
    assert result.critique.approved is True
    assert "31%" in result.writer.full_script
    assert SOURCE in writer_prompts[0]
    assert "3x" in writer_prompts[1]
    assert result.director.visual_hook_overlay == "YOUR PROMPT IS DOING REPEAT"


def test_director_outage_keeps_written_script() -> None:
    plugin = DomainPluginRegistry().get("ai_engineering")
    script = f"{GOOD_BODY} Latency fell 31%."

    def runner(prompt: str, system: str, role: str = "") -> str:
        if role == "director":
            raise RuntimeError("503 UNAVAILABLE")
        if role == "writer":
            return _writer(script)
        if role == "verifier":
            return verifier_reply(script)
        if role == "strategist_critique":
            return json.dumps(
                {
                    "hook_tension_score": 9,
                    "info_density_score": 9,
                    "value_delta_score": 9,
                    "technical_precision_score": 9,
                    "sentiment_summary": "Strong",
                    "failing_sections": [],
                    "revision_instructions": "",
                }
            )
        return strategist_reply(SOURCE)

    result = EducationTrackPlugin().execute_chain(
        _topic(), llm_runner=runner, domain_plugin=plugin
    )

    assert result.writer.full_script == script
    assert result.critique.approved is True
    assert "benchmark" not in result.storyboard.opening_visual_hook.lower()


def test_critique_outage_keeps_script_as_not_evaluated() -> None:
    plugin = DomainPluginRegistry().get("ai_engineering")
    script = f"{GOOD_BODY} Latency fell 31%."
    writer_calls = 0

    def runner(prompt: str, system: str, role: str = "") -> str:
        nonlocal writer_calls
        if role == "strategist_critique":
            raise RuntimeError("503 UNAVAILABLE")
        if role == "writer":
            writer_calls += 1
            return _writer(script)
        if role == "director":
            return "{}"
        return strategist_reply(SOURCE)

    result = EducationTrackPlugin().execute_chain(
        _topic(), llm_runner=runner, domain_plugin=plugin
    )

    assert result.writer.full_script == script
    assert result.critique.approved is False
    assert result.critique.sentiment_summary.startswith(
        "Strategist evaluation unavailable"
    )
    assert writer_calls == 1


def test_quota_error_is_not_retried_under_another_role() -> None:
    manager = MagicMock()
    manager.generate.return_value = InferenceResult(
        text="",
        provider="gemini",
        model="gemini-2.5-flash",
        retries=0,
        duration_seconds=0.0,
        success=False,
        error="429",
        provider_error=ProviderError(
            "limited", True, 429, ErrorCategory.RATE_LIMIT, "retryDelay': '37s'"
        ),
    )
    runner = TieredLLMRunner(deep_manager=manager, fast_manager=manager)

    with pytest.raises(ProviderQuotaError, match="37 seconds"):
        EducationTrackPlugin().execute_chain(_topic(), llm_runner=runner)
    assert manager.generate.call_count == 1


def test_daily_quota_message() -> None:
    error = ProviderError(
        "limited",
        True,
        429,
        ErrorCategory.RATE_LIMIT,
        "GenerateRequestsPerDayPerProjectPerModel",
    )
    assert "daily free quota limit reached" in quota_error_message(error)


def test_generate_route_returns_429_for_education_quota() -> None:
    client = MagicMock()
    client.ensure_evidence_bundle.return_value = (None, "offline_skipped")
    client.execute_creative_chain.side_effect = ProviderQuotaError(
        "Gemini rate limit reached (429). Wait a minute and try again."
    )
    app = create_app()
    app.dependency_overrides[get_service_client] = lambda: client

    response = TestClient(app).post(
        "/scripts/generate", json={"topic_id": "topic-1", "plugin_id": "ai_engineering"}
    )

    assert response.status_code == 429
    assert "rate limit reached" in response.json()["detail"]
