"""Stage 1: Tests for validated inference cache.

Covers:
- A cached reply that fails the Pydantic validator is ignored; the provider is called.
- An invalid fresh reply is not written to cache.
- A valid reply is cached and reused.
- No validator keeps existing cache behaviour (backward compat).
- An invalid fresh reply is returned to the caller but not cached (Stage 2 handles repair).
- Regression: the exact real-world pain_pc payload is rejected by the strategist validator.
- Gaming runner calls pass validate=None so gaming is unaffected.

No live API calls are made.
"""

import json
from pathlib import Path
from typing import Optional
from unittest.mock import MagicMock

import pytest

from content_creation.inference.cache import InferenceCache
from content_creation.inference.manager import InferenceManager
from content_creation.inference.providers.base import InferenceResult

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

# A payload that passes StrategistOutput Pydantic validation.
_VALID_STRATEGIST_JSON = json.dumps(
    {
        "pain_point": "Engineers struggle with LLM serving latency.",
        "common_belief": "Scaling GPUs is the only fix.",
        "contrarian_reality": "Speculative decoding cuts latency by 60%.",
        "proof_hit": "Production benchmarks show 2.8x speedup.",
        "target_emotion": "revelation",
        "hook": {
            "context_lean": "If you are deploying LLMs,",
            "scroll_stop_interjection": "pause.",
            "contrarian_snapback": "More GPUs is the wrong answer.",
        },
        "teachable_point": "Speculative decoding verifies draft tokens in parallel.",
        "angle": "mechanism",
        "angle_evidence": "Speculative decoding cuts latency",
    }
)

# The exact real-world poisoned payload from the cache (pain_pc instead of pain_point,
# but hook is present — this is what the old "any key" approach incorrectly accepted).
_PAIN_PC_PAYLOAD = json.dumps(
    {
        "pain_pc": "x",
        "common_belief": "x",
        "contrarian_reality": "x",
        "proof_hit": "x",
        "target_emotion": "x",
        "hook": {
            "context_lean": "x",
            "scroll_stop_interjection": "x",
            "contrarian_snapback": "x",
        },
    }
)

_VALID_WRITER_JSON = json.dumps(
    {
        "hook_spoken": "Hook text.",
        "body_spoken": "Body text.",
        "call_to_action": "Drop a comment.",
        "estimated_duration_sec": 42,
        "full_script": "Hook text. Body text. Drop a comment.",
        "word_count": 7,
        "key_takeaway": "Key takeaway here.",
        "claim_ledger": [
            {
                "sentence": "Hook text. Body text. Drop a comment.",
                "type": "editorial",
                "quote": None,
            }
        ],
    }
)

_VALID_DIRECTOR_SCENES_JSON = json.dumps(
    {
        "visual_hook_overlay": "STOP WASTING GPUS",
        "scenes": [
            {
                "scene_number": 1,
                "visual_cue": "Architecture diagram showing speculative decoding",
                "spoken_line": "If you are deploying LLMs,",
                "sfx_cue": "digital riser",
                "vocal_energy": "punchy / high energy",
                "duration_sec": 3.5,
            }
        ],
        "target_duration_sec": 42,
    }
)


def _make_result(text: str, success: bool = True) -> InferenceResult:
    return InferenceResult(
        text=text,
        provider="gemini",
        model="gemini-test",
        retries=0,
        duration_seconds=0.1,
        success=success,
    )


def _build_manager(tmp_path: Path, provider_mock: MagicMock) -> InferenceManager:
    """Build an InferenceManager wired to a mock provider, no fallback, file cache in tmp_path."""
    from content_creation.inference.health import HealthTracker
    from content_creation.inference.retry import RetryManager

    mgr = InferenceManager.__new__(InferenceManager)
    mgr._provider = provider_mock
    mgr._fallback = None
    mgr._free_providers = []
    mgr._cache = InferenceCache(cache_dir=tmp_path)
    mgr._retry_manager = RetryManager()
    mgr._health = HealthTracker()
    return mgr


def _strategist_validator():
    from content_creation.ui.services.client import _education_role_validator

    v = _education_role_validator("strategist")
    assert v is not None
    return v


# ---------------------------------------------------------------------------
# Test: cached reply fails Pydantic validator → provider is called
# ---------------------------------------------------------------------------


def test_cached_reply_failing_validator_calls_provider(tmp_path: Path) -> None:
    """A stale cached entry that fails Pydantic parse is bypassed; the provider is called."""
    provider = MagicMock()
    provider.provider_name = "gemini"
    provider.model_name = "gemini-test"
    provider.generate_once.return_value = _make_result(_VALID_STRATEGIST_JSON)

    mgr = _build_manager(tmp_path, provider)

    # Pre-seed with a payload that has hook but not pain_point → StrategistOutput raises.
    mgr._cache.put(
        "prompt-a",
        _make_result(_PAIN_PC_PAYLOAD),
    )

    validator = _strategist_validator()
    result = mgr.generate("prompt-a", validate=validator)

    provider.generate_once.assert_called_once()
    assert result.text == _VALID_STRATEGIST_JSON


# ---------------------------------------------------------------------------
# Test: invalid fresh reply is not written to cache
# ---------------------------------------------------------------------------


def test_invalid_fresh_reply_not_cached(tmp_path: Path) -> None:
    """A fresh reply that fails Pydantic validation must not be written to cache."""
    provider = MagicMock()
    provider.provider_name = "gemini"
    provider.model_name = "gemini-test"
    provider.generate_once.return_value = _make_result(_PAIN_PC_PAYLOAD)

    mgr = _build_manager(tmp_path, provider)

    mgr.generate("prompt-b", validate=_strategist_validator())

    assert list(tmp_path.glob("*.json")) == []


# ---------------------------------------------------------------------------
# Test: valid reply is cached and reused on next call
# ---------------------------------------------------------------------------


def test_valid_reply_is_cached_and_reused(tmp_path: Path) -> None:
    """A reply that passes Pydantic validation is written and served from cache."""
    provider = MagicMock()
    provider.provider_name = "gemini"
    provider.model_name = "gemini-test"
    provider.generate_once.return_value = _make_result(_VALID_STRATEGIST_JSON)

    mgr = _build_manager(tmp_path, provider)
    validator = _strategist_validator()

    result1 = mgr.generate("prompt-c", validate=validator)
    result2 = mgr.generate("prompt-c", validate=validator)

    assert provider.generate_once.call_count == 1
    assert result1.text == result2.text


# ---------------------------------------------------------------------------
# Test: no validator keeps old cache behaviour
# ---------------------------------------------------------------------------


def test_no_validator_uses_cache_unconditionally(tmp_path: Path) -> None:
    """When no validator is supplied, any cached reply is returned without inspection."""
    provider = MagicMock()
    provider.provider_name = "gemini"
    provider.model_name = "gemini-test"
    provider.generate_once.return_value = _make_result(_VALID_STRATEGIST_JSON)

    mgr = _build_manager(tmp_path, provider)
    mgr._cache.put("prompt-d", _make_result(_PAIN_PC_PAYLOAD))

    result = mgr.generate("prompt-d")  # no validator

    provider.generate_once.assert_not_called()
    assert result.text == _PAIN_PC_PAYLOAD


# ---------------------------------------------------------------------------
# Test: invalid fresh reply is returned but not cached (Stage 2 handles repair)
# ---------------------------------------------------------------------------


def test_invalid_fresh_reply_is_returned_but_not_cached(tmp_path: Path) -> None:
    """An invalid fresh reply is returned to the caller so Stage 2 can attempt repair,
    but it must not be persisted to cache."""
    provider = MagicMock()
    provider.provider_name = "gemini"
    provider.model_name = "gemini-test"
    provider.generate_once.return_value = _make_result(_PAIN_PC_PAYLOAD)

    mgr = _build_manager(tmp_path, provider)

    result = mgr.generate("prompt-e", validate=_strategist_validator())

    provider.generate_once.assert_called_once()
    assert result.text == _PAIN_PC_PAYLOAD  # caller receives it
    assert list(tmp_path.glob("*.json")) == []  # not cached


# ---------------------------------------------------------------------------
# Regression: exact pain_pc payload with hook present is rejected
# ---------------------------------------------------------------------------


def test_pain_pc_payload_with_hook_is_rejected_by_strategist_validator() -> None:
    """The old 'any key' approach accepted this because hook is present.
    The Pydantic validator must reject it because pain_point is missing."""
    from content_creation.ui.services.client import _education_role_validator

    v = _education_role_validator("strategist")
    assert v is not None
    assert (
        v(_PAIN_PC_PAYLOAD) is False
    ), "Payload with pain_pc (not pain_point) must be rejected even though hook is present"


# ---------------------------------------------------------------------------
# Test: _education_role_validator unit tests
# ---------------------------------------------------------------------------


def test_education_role_validator_strategist_valid() -> None:
    from content_creation.ui.services.client import _education_role_validator

    v = _education_role_validator("strategist")
    assert v is not None
    assert v(_VALID_STRATEGIST_JSON) is True


def test_education_role_validator_strategist_missing_pain_point() -> None:
    from content_creation.ui.services.client import _education_role_validator

    v = _education_role_validator("strategist")
    assert v is not None
    assert v(_PAIN_PC_PAYLOAD) is False


def test_education_role_validator_writer_valid() -> None:
    from content_creation.ui.services.client import _education_role_validator

    v = _education_role_validator("writer")
    assert v is not None
    assert v(_VALID_WRITER_JSON) is True


def test_education_role_validator_writer_missing_key() -> None:
    from content_creation.ui.services.client import _education_role_validator

    v = _education_role_validator("writer")
    assert v is not None
    # Missing call_to_action, full_script, key_takeaway — WriterOutput will raise.
    assert v('{"hook_spoken":"a","body_spoken":"b"}') is False


def test_education_role_validator_director_accepts_scenes() -> None:
    from content_creation.ui.services.client import _education_role_validator

    v = _education_role_validator("director")
    assert v is not None
    assert v(_VALID_DIRECTOR_SCENES_JSON) is True


def test_education_role_validator_director_rejects_no_key() -> None:
    from content_creation.ui.services.client import _education_role_validator

    v = _education_role_validator("director")
    assert v is not None
    assert v('{"other":"x"}') is False


def test_education_role_validator_unknown_role_returns_none() -> None:
    from content_creation.ui.services.client import _education_role_validator

    assert _education_role_validator("gaming") is None
    assert _education_role_validator("gaming_esports") is None
    assert _education_role_validator("") is None
    assert _education_role_validator("unknown_role") is None


def test_education_role_validator_rejects_non_json() -> None:
    from content_creation.ui.services.client import _education_role_validator

    v = _education_role_validator("strategist")
    assert v is not None
    assert v("not json at all") is False
    assert v("") is False
    assert v('["list", "not", "dict"]') is False


# ---------------------------------------------------------------------------
# Test: gaming runner passes validate=None (not affected by Education gate)
# ---------------------------------------------------------------------------


def test_gaming_runner_passes_validate_none(tmp_path: Path) -> None:
    """A TieredLLMRunner with validate_education=False (default) calls mgr.generate
    without a validator, so gaming and other callers are unaffected."""
    from content_creation.ui.services.client import TieredLLMRunner

    deep_mgr = MagicMock()
    fast_mgr = MagicMock()

    captured_kwargs: dict = {}

    def _generate(prompt: str, task_type: str = "general", **kwargs) -> InferenceResult:
        captured_kwargs.update(kwargs)
        return _make_result(_VALID_STRATEGIST_JSON)

    deep_mgr.generate.side_effect = _generate

    # validate_education defaults to False — simulates a gaming caller.
    runner = TieredLLMRunner(deep_manager=deep_mgr, fast_manager=fast_mgr)
    assert runner.validate_education is False

    runner("some prompt", "system", role="strategist")

    # validate must be None when validate_education is False.
    assert captured_kwargs.get("validate") is None


def test_ai_engineering_runner_passes_pydantic_validator(tmp_path: Path) -> None:
    """A TieredLLMRunner with validate_education=True passes the Pydantic validator."""
    from content_creation.ui.services.client import TieredLLMRunner

    deep_mgr = MagicMock()
    fast_mgr = MagicMock()

    captured_kwargs: dict = {}

    def _generate(prompt: str, task_type: str = "general", **kwargs) -> InferenceResult:
        captured_kwargs.update(kwargs)
        return _make_result(_VALID_STRATEGIST_JSON)

    deep_mgr.generate.side_effect = _generate

    runner = TieredLLMRunner(
        deep_manager=deep_mgr, fast_manager=fast_mgr, validate_education=True
    )

    runner("some prompt", "system", role="strategist")

    # validate must be a callable, not None.
    assert callable(
        captured_kwargs.get("validate")
    ), "validate_education=True must wire a Pydantic validator to mgr.generate"
