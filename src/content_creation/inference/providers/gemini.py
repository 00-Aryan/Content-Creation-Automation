"""Gemini provider implementation."""

import logging
from typing import Optional

from google import genai
from google.genai import errors, types

from content_creation.inference.models import ErrorCategory, ProviderError
from content_creation.inference.models_config import (
    ModelTier,
    load_models_config,
    resolve_model,
)
from content_creation.inference.providers.base import BaseProvider, InferenceResult

logger = logging.getLogger(__name__)


def _classify_client_error(e: errors.APIError) -> ProviderError:
    """Normalize a Gemini ClientError into a structured ProviderError."""
    code = getattr(e, "code", None)
    if code == 429:
        return ProviderError(
            message="Rate limited by Gemini API",
            retryable="PerDay"
            not in str(e),  # A daily quota cannot recover during backoff.
            status_code=429,
            category=ErrorCategory.RATE_LIMIT,
            raw_error=str(e),
        )
    if code in (401, 403):
        return ProviderError(
            message="Authentication/authorization failure",
            retryable=False,
            status_code=code,
            category=ErrorCategory.AUTH,
            raw_error=str(e),
        )
    if code == 400:
        if "API_KEY_INVALID" in str(e).upper():
            return ProviderError(
                message="Invalid Gemini API key (API_KEY_INVALID)",
                retryable=False,
                status_code=400,
                category=ErrorCategory.AUTH,
                raw_error=str(e),
            )
        return ProviderError(
            message="Invalid request",
            retryable=False,
            status_code=400,
            category=ErrorCategory.INVALID_REQUEST,
            raw_error=str(e),
        )
    if code and code >= 500:
        return ProviderError(
            message="Gemini server error",
            retryable=True,
            status_code=code,
            category=ErrorCategory.SERVER_ERROR,
            raw_error=str(e),
        )
    return ProviderError(
        message=str(e),
        retryable=False,
        status_code=code,
        category=ErrorCategory.UNKNOWN,
        raw_error=str(e),
    )


def _classify_generic_error(e: Exception) -> ProviderError:
    """Normalize an unexpected exception into a structured ProviderError."""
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


class GeminiProvider(BaseProvider):
    """Provider adapter for Google Gemini API (transport-only)."""

    def __init__(self, api_key: str, model: Optional[str] = None):
        timeout_ms = int(
            load_models_config().defaults["request_timeout_seconds"] * 1000
        )
        self._client = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=timeout_ms)
        )
        self._model = model or resolve_model(
            ModelTier.FAST_EXECUTION, require_live_key=True
        )

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model

    def generate(self, prompt: str) -> InferenceResult:
        """Generate with retry — delegates to InferenceManager.

        Kept for backward compatibility. Direct callers should prefer
        using InferenceManager which owns retry orchestration.
        """
        return self.generate_once(prompt)

    def generate_once(self, prompt: str, json_mode: bool = False) -> InferenceResult:
        """Send a single request to Gemini. No retry logic."""
        try:
            config = (
                types.GenerateContentConfig(response_mime_type="application/json")
                if json_mode
                else None
            )
            response = self._client.models.generate_content(
                model=self._model,
                contents=prompt,
                config=config,
            )
            raw = (
                (response.text or "")
                .strip()
                .removeprefix("```json")
                .removesuffix("```")
                .strip()
            )
            usage = getattr(response, "usage_metadata", None)
            p_raw = getattr(usage, "prompt_token_count", 0) if usage is not None else 0
            c_raw = (
                getattr(usage, "candidates_token_count", 0) if usage is not None else 0
            )
            prompt_tokens = int(p_raw) if isinstance(p_raw, (int, float)) else 0
            completion_tokens = int(c_raw) if isinstance(c_raw, (int, float)) else 0
            return InferenceResult(
                text=raw,
                provider=self.provider_name,
                model=self._model,
                retries=0,
                duration_seconds=0.0,
                success=True,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )
        except errors.APIError as e:
            provider_error = _classify_client_error(e)
            return InferenceResult(
                text="",
                provider=self.provider_name,
                model=self._model,
                retries=0,
                duration_seconds=0.0,
                success=False,
                error=f"{e.code}: {e}",
                provider_error=provider_error,
            )
        except Exception as e:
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
