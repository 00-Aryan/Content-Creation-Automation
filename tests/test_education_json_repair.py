"""Stage 2: Education JSON output is requested as JSON and repaired at most once."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from content_creation.inference.models import (
    ProviderInvalidResponseError,
    ProviderQuotaError,
)
from content_creation.inference.providers.gemini import GeminiProvider
from content_creation.tracks.base import ProductionTopic
from content_creation.tracks.education.domain_plugins import DomainPluginRegistry
from content_creation.tracks.education.plugin import EducationTrackPlugin
from tests.education_replies import strategist_reply

AI = DomainPluginRegistry().get("ai_engineering")
GAMING = DomainPluginRegistry().get("gaming_esports")
HOOK = {
    "context_lean": "x",
    "scroll_stop_interjection": "x",
    "contrarian_snapback": "x",
}
VALID = strategist_reply("notes")
POISONED = json.dumps(
    {
        "pain_pc": "x",
        "common_belief": "x",
        "contrarian_reality": "x",
        "proof_hit": "x",
        "target_emotion": "x",
        "hook": HOOK,
    }
)


def _runner(*replies):
    calls = []

    def run(user_prompt, system_prompt, role=None):
        calls.append(user_prompt)
        reply = replies[len(calls) - 1]
        if isinstance(reply, Exception):
            raise reply
        return reply

    return run, calls


def _strategist(runner, domain_plugin):
    topic = ProductionTopic(
        title="Prompt caching", raw_context="notes", status="pinned"
    )
    return EducationTrackPlugin()._run_strategist(
        topic, runner, domain_plugin=domain_plugin, source_material="notes"
    )


def test_misspelled_key_is_repaired_on_second_call():
    run, calls = _runner(POISONED, VALID)
    assert _strategist(run, AI).angle == "surprising_fact"
    assert len(calls) == 2
    assert "angle_evidence" in calls[1] and "Previous reply" in calls[1]


def test_second_invalid_reply_raises_invalid_response_error():
    run, calls = _runner(POISONED, POISONED, VALID)
    with pytest.raises(ProviderInvalidResponseError):
        _strategist(run, AI)
    assert len(calls) == 2


def test_quota_error_makes_no_repair_call():
    run, calls = _runner(ProviderQuotaError("Daily limit"), VALID)
    with pytest.raises(ProviderQuotaError):
        _strategist(run, AI)
    assert len(calls) == 1


def test_gaming_invalid_reply_is_not_repaired():
    run, calls = _runner('{"pain_pc": "x"}', VALID)
    with pytest.raises(ValueError):
        _strategist(run, GAMING)
    assert len(calls) == 1


def test_gemini_requests_json_only_in_json_mode():
    provider = GeminiProvider.__new__(GeminiProvider)
    provider._model = "test-model"
    provider._client = MagicMock()
    provider._client.models.generate_content.return_value = SimpleNamespace(text="{}")

    provider.generate_once("prompt", json_mode=True)
    assert (
        provider._client.models.generate_content.call_args.kwargs[
            "config"
        ].response_mime_type
        == "application/json"
    )

    provider.generate_once("prompt")
    assert provider._client.models.generate_content.call_args.kwargs["config"] is None
