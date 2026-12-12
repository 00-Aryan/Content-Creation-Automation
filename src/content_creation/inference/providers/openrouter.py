"""OpenRouter provider implementation."""

import logging
from typing import Optional

import requests

from content_creation.inference.models import ErrorCategory, ProviderError
from content_creation.inference.models_config import load_models_config
from content_creation.inference.providers.base import BaseProvider, InferenceResult

logger = logging.getLogger(__name__)

_API_URL = "https://openrouter.ai/api/v1/chat/completions"


def _classify_http_error(status_code: int, body: str) -> ProviderError:
    """Normalize an HTTP error response into a structured ProviderError."""
    if status_code == 429:
        return ProviderError(
            message="Rate limited by OpenRouter API",
            retryable=True,
            status_code=429,
            category=ErrorCategory.RATE_LIMIT,
            raw_error=body,
        )
    if status_code in (401, 403):
        return ProviderError(
            message="Authentication/authorization failure",
            retryable=False,
            status_code=status_code,
            category=ErrorCategory.AUTH,
            raw_error=body,
        )
    if status_code == 400:
        return ProviderError(
            message="Invalid request",
            retryable=False,
            status_code=400,
            category=ErrorCategory.INVALID_REQUEST,
            raw_error=body,
        )
    if status_code >= 500:
        return ProviderError(
            message="OpenRouter server error",
            retryable=True,
            status_code=status_code,
            category=ErrorCategory.SERVER_ERROR,
            raw_error=body,
        )
    return ProviderError(
        message=f"HTTP {status_code}",
        retryable=False,
        status_code=status_code,
        category=ErrorCategory.UNKNOWN,
        raw_error=body,
    )


def _classify_generic_error(e: Exception) -> ProviderError:
    """Normalize a network/unexpected exception into a structured ProviderError."""
    return ProviderError(
        message=str(e),
        retryable=False,
        category=(
            ErrorCategory.NETWORK
            if any(t in str(e).lower() for t in ("connect", "timed out", "timeout"))
            else ErrorCategory.UNKNOWN
        ),
        raw_error=str(e),
    )


class OpenRouterProvider(BaseProvider):
    """Provider adapter for OpenRouter API (OpenAI-compatible)."""

    def __init__(self, api_key: str, model: Optional[str] = None):
        self._api_key = api_key
        self._model = (
            model or load_models_config().defaults["openrouter_free_models"][0]
        )

    @property
    def provider_name(self) -> str:
        return "openrouter"

    @property
    def model_name(self) -> str:
        return self._model

    def generate(self, prompt: str) -> InferenceResult:
        """Generate — delegates to generate_once (retry owned by InferenceManager)."""
        return self.generate_once(prompt)

    def generate_once(self, prompt: str, json_mode: bool = False) -> InferenceResult:
        """Send a single request to OpenRouter. No retry logic.

        json_mode is accepted but not sent: free models differ in JSON-mode support,
        so the caller's validator and repair step handle format errors instead.
        """
        try:
            resp = requests.post(
                _API_URL,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self._model,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=load_models_config().defaults["request_timeout_seconds"],
            )

            if resp.status_code != 200:
                provider_error = _classify_http_error(resp.status_code, resp.text)
                return InferenceResult(
                    text="",
                    provider=self.provider_name,
                    model=self._model,
                    retries=0,
                    duration_seconds=0.0,
                    success=False,
                    error=f"{resp.status_code}: {resp.text[:200]}",
                    provider_error=provider_error,
                )

            data = resp.json()
            text = (data["choices"][0]["message"].get("content") or "").strip()
            text = text.removeprefix("```json").removesuffix("```").strip()
            if not text:
                # Some free reasoning models spend the whole budget and return no answer.
                return InferenceResult(
                    text="",
                    provider=self.provider_name,
                    model=self._model,
                    retries=0,
                    duration_seconds=0.0,
                    success=False,
                    error="OpenRouter returned an empty response",
                    provider_error=ProviderError(
                        message="OpenRouter returned an empty response",
                        retryable=False,
                        category=ErrorCategory.SERVER_ERROR,
                    ),
                )
            usage = data.get("usage") if isinstance(data, dict) else None
            p_raw = usage.get("prompt_tokens", 0) if isinstance(usage, dict) else 0
            c_raw = usage.get("completion_tokens", 0) if isinstance(usage, dict) else 0
            prompt_tokens = int(p_raw) if isinstance(p_raw, (int, float)) else 0
            completion_tokens = int(c_raw) if isinstance(c_raw, (int, float)) else 0
            return InferenceResult(
                text=text,
                provider=self.provider_name,
                model=self._model,
                retries=0,
                duration_seconds=0.0,
                success=True,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )

        except (
            requests.RequestException,
            ValueError,
            KeyError,
            IndexError,
            AttributeError,
        ) as e:
            provider_error = _classify_generic_error(e)
            return InferenceResult(
                text="",
                provider=self.provider_name,
                model=self._model,
                retries=0,
                duration_seconds=0.0,
                success=False,
                error=str(e),
                provider_error=provider_error,
            )
