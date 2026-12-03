"""Free OpenRouter failover after Gemini quota or outage errors."""

from unittest.mock import MagicMock, patch

from content_creation.inference.manager import InferenceManager
from content_creation.inference.models import ErrorCategory, ProviderError
from content_creation.inference.models_config import load_models_config
from content_creation.inference.providers.base import InferenceResult
from content_creation.inference.providers.openrouter import OpenRouterProvider


class StubProvider:
    provider_name = "stub"

    def __init__(self, model_name: str, result: InferenceResult):
        self.model_name = model_name
        self.result = result
        self.calls = 0

    def generate_once(self, prompt: str) -> InferenceResult:
        self.calls += 1
        return self.result


def _failed(category: ErrorCategory, status_code: int) -> InferenceResult:
    return InferenceResult(
        text="",
        provider="stub",
        model="stub",
        retries=0,
        duration_seconds=0.0,
        success=False,
        error=f"{status_code}",
        provider_error=ProviderError(
            message=str(status_code),
            retryable=False,
            status_code=status_code,
            category=category,
        ),
    )


def _ok(text: str) -> InferenceResult:
    return InferenceResult(
        text=text,
        provider="stub",
        model="free",
        retries=0,
        duration_seconds=0.0,
        success=True,
    )


def _manager(primary, fallback, free) -> InferenceManager:
    manager = InferenceManager(api_key="test", fallback="gemini", enable_cache=False)
    manager._provider, manager._fallback, manager._free_providers = (
        primary,
        fallback,
        free,
    )
    return manager


def test_quota_and_outage_move_to_next_free_model():
    for category, code in (
        (ErrorCategory.RATE_LIMIT, 429),
        (ErrorCategory.SERVER_ERROR, 503),
    ):
        busy = StubProvider("free-a", _failed(ErrorCategory.RATE_LIMIT, 429))
        working = StubProvider("free-b", _ok("answer"))
        manager = _manager(
            StubProvider("primary", _failed(category, code)),
            StubProvider("fallback", _failed(category, code)),
            [busy, working],
        )

        assert manager.generate("prompt").text == "answer"
        assert (busy.calls, working.calls) == (1, 1)


def test_auth_error_does_not_spend_free_requests():
    free = StubProvider("free", _ok("answer"))
    manager = _manager(
        StubProvider("primary", _failed(ErrorCategory.AUTH, 401)),
        StubProvider("fallback", _failed(ErrorCategory.AUTH, 401)),
        [free],
    )

    assert manager.generate("prompt").success is False
    assert free.calls == 0


def test_all_free_models_failing_keeps_original_error():
    manager = _manager(
        StubProvider("primary", _failed(ErrorCategory.RATE_LIMIT, 429)),
        StubProvider("fallback", _failed(ErrorCategory.RATE_LIMIT, 429)),
        [StubProvider("free", _failed(ErrorCategory.SERVER_ERROR, 503))],
    )

    result = manager.generate("prompt")
    assert result.success is False
    assert result.provider_error.category == ErrorCategory.RATE_LIMIT


def test_openrouter_empty_content_is_a_failure():
    response = MagicMock(status_code=200)
    response.json.return_value = {"choices": [{"message": {"content": None}}]}

    with patch(
        "content_creation.inference.providers.openrouter.requests.post",
        return_value=response,
    ):
        result = OpenRouterProvider(api_key="test", model="free").generate_once(
            "prompt"
        )

    assert result.success is False
    assert result.provider_error.category == ErrorCategory.SERVER_ERROR


def test_free_model_list_comes_from_config():
    models = load_models_config().defaults["openrouter_free_models"]
    assert models and all(m.endswith(":free") or m == "openrouter/free" for m in models)
