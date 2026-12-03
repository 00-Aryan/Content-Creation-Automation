"""Inference manager — lightweight routing to providers."""

import logging
from pathlib import Path
from typing import Callable, Optional

from content_creation.inference.cache import InferenceCache
from content_creation.inference.health import HealthTracker
from content_creation.inference.models import ErrorCategory
from content_creation.inference.models_config import load_models_config
from content_creation.inference.providers.base import BaseProvider, InferenceResult
from content_creation.inference.providers.gemini import GeminiProvider
from content_creation.inference.providers.openrouter import OpenRouterProvider
from content_creation.inference.retry import RetryManager

logger = logging.getLogger(__name__)

_PROVIDER_REGISTRY: dict[str, type[BaseProvider]] = {
    "gemini": GeminiProvider,
    "openrouter": OpenRouterProvider,
}

_DEFAULT_PROVIDER = "gemini"
_FAILOVER_CATEGORIES = {
    ErrorCategory.RATE_LIMIT,
    ErrorCategory.SERVER_ERROR,
    ErrorCategory.NETWORK,
}


class InferenceManager:
    """Routes inference requests to the configured provider."""

    @staticmethod
    def is_available() -> bool:
        """Checks if the default generation service is available."""
        from content_creation.inference.credentials import resolve_credential

        return bool(resolve_credential("GEMINI_API_KEY"))

    def __init__(
        self,
        api_key: Optional[str] = None,
        provider: str = _DEFAULT_PROVIDER,
        model: Optional[str] = None,
        fallback: Optional[str] = None,
        fallback_api_key: Optional[str] = None,
        fallback_model: Optional[str] = None,
        cache_dir: Optional[Path] = None,
        enable_cache: bool = True,
    ):
        from content_creation.inference.credentials import resolve_credential

        if not api_key:
            if provider == "gemini":
                api_key = resolve_credential("GEMINI_API_KEY")
            elif provider == "openrouter":
                api_key = resolve_credential("OPENROUTER_API_KEY")

        # Missing credentials are tolerated at construction time so that the
        # application can boot without an API key (e.g. health checks, UI-only
        # deployments). The failure is raised on first use instead.
        self._missing_key_error: Optional[str] = None
        if not api_key:
            self._missing_key_error = f"API key not found for provider '{provider}'"

        if fallback is None:
            openrouter_key = resolve_credential("OPENROUTER_API_KEY")
            if openrouter_key:
                fallback = "openrouter"
                fallback_api_key = openrouter_key

        self._provider: Optional[BaseProvider] = None
        self._fallback: Optional[BaseProvider] = None
        if api_key:
            self._provider = self._build_provider(provider, api_key, model)
            if fallback:
                self._fallback = self._build_provider(
                    fallback, fallback_api_key or api_key, fallback_model
                )
        free_key = resolve_credential("OPENROUTER_API_KEY")
        used_models = {
            self._provider.model_name if self._provider else None,
            getattr(self._fallback, "model_name", None),
        }
        free_models = (
            load_models_config().defaults.get("openrouter_free_models", [])
            if free_key
            else []
        )
        self._free_providers = [
            self._build_provider("openrouter", free_key, free_model)
            for free_model in free_models
            if free_model not in used_models
        ]
        self._retry_manager = RetryManager()
        self._health = HealthTracker()
        self._cache = InferenceCache(cache_dir=cache_dir) if enable_cache else None

    @staticmethod
    def _build_provider(name: str, api_key: str, model: Optional[str]) -> BaseProvider:
        provider_cls = _PROVIDER_REGISTRY.get(name)
        if provider_cls is None:
            raise ValueError(
                f"Unknown provider '{name}'. "
                f"Available: {list(_PROVIDER_REGISTRY.keys())}"
            )
        kwargs = {"api_key": api_key}
        if model is not None:
            kwargs["model"] = model
        return provider_cls(**kwargs)

    @property
    def health(self) -> HealthTracker:
        """Expose health tracker for external queries."""
        return self._health

    def generate(
        self,
        prompt: str,
        task_type: str = "general",
        validate: Optional[Callable[[str], bool]] = None,
    ) -> InferenceResult:
        """Generate a response via the active provider, with optional failover.

        Args:
            prompt: Full prompt string.
            task_type: Label for logging (e.g. 'brief_generation').
            validate: Optional callable that returns True when the reply text is
                acceptable.  When supplied:
                - A cached reply that fails validation is ignored; the provider
                  is called instead (old poisoned entries are bypassed at read
                  time without deleting cache files).
                - A fresh reply is written to cache only after it passes.
                - A failing fresh reply is not cached so the next fallback model
                  can try.
                Existing callers that pass no validator are unaffected.

        Returns:
            InferenceResult from the provider.
        """
        if self._provider is None:
            raise ValueError(
                self._missing_key_error or "Inference provider unavailable"
            )

        # Cache lookup
        if self._cache:
            cached = self._cache.get(
                prompt, self._provider.provider_name, self._provider.model_name
            )
            if cached is not None:
                if validate is None or validate(cached.text):
                    return cached
                logger.info(
                    "[cache] bypass key=%.12s reason=validation_failed",
                    self._cache._cache_key(
                        prompt, self._provider.provider_name, self._provider.model_name
                    ),
                )

        primary = self._provider
        primary_health = self._health.get(primary.provider_name)

        # If primary is in cooldown and fallback is available, skip to fallback
        if primary_health.in_cooldown and self._fallback:
            logger.warning(
                f"[failover] provider={primary.provider_name} reason=cooldown "
                f"fallback={self._fallback.provider_name}"
            )
            result = self._execute_with(
                self._fallback,
                prompt,
                task_type,
                retry=not self._free_providers,
                validate=validate,
            )
            return self._try_free_models(result, prompt, task_type, validate=validate)

        # Normal primary execution
        # With another model ready, waiting on this one only burns free-tier time.
        result = self._execute_with(
            primary,
            prompt,
            task_type,
            retry=self._fallback is None and not self._free_providers,
            validate=validate,
        )

        # If primary failed and fallback is configured, attempt single-step failover
        if not result.success and self._fallback:
            logger.warning(
                f"[failover] provider={primary.provider_name} reason=retry_exhausted "
                f"fallback={self._fallback.provider_name}"
            )
            result = self._execute_with(
                self._fallback,
                prompt,
                task_type,
                retry=not self._free_providers,
                validate=validate,
            )

        return self._try_free_models(result, prompt, task_type, validate=validate)

    def _try_free_models(
        self,
        failed: InferenceResult,
        prompt: str,
        task_type: str,
        validate: Optional[Callable[[str], bool]] = None,
    ) -> InferenceResult:
        """Try free models after quota or outage errors, preserving the original error if all fail."""
        if (
            failed.success
            or not failed.provider_error
            or failed.provider_error.category not in _FAILOVER_CATEGORIES
        ):
            return failed
        for provider in self._free_providers:
            logger.warning(
                f"[failover] provider=openrouter model={provider.model_name}"
            )
            result = self._execute_with(
                provider, prompt, task_type, retry=False, validate=validate
            )
            if result.success and result.text.strip():
                return result
        return failed

    def _execute_with(
        self,
        provider: BaseProvider,
        prompt: str,
        task_type: str,
        retry: bool = True,
        validate: Optional[Callable[[str], bool]] = None,
    ) -> InferenceResult:
        """Execute inference with a specific provider through retry infrastructure."""
        logger.info(
            f"[inference] task={task_type} provider={provider.provider_name} "
            f"model={provider.model_name}"
        )

        # A validator means the caller expects JSON, so ask the provider for JSON output.
        if validate:
            attempt = lambda: provider.generate_once(
                prompt, json_mode=True
            )  # noqa: E731
        else:
            attempt = lambda: provider.generate_once(prompt)  # noqa: E731
        result = self._retry_manager.execute(attempt) if retry else attempt()

        if result.success:
            self._health.record_success(result.provider)
            if self._cache:
                # Only cache when the reply passes the caller's validator (if any).
                if validate is None or validate(result.text):
                    self._cache.put(prompt, result)
                else:
                    logger.info(
                        "[inference] task=%s validation_failed provider=%s — skipping cache write",
                        task_type,
                        provider.provider_name,
                    )
        else:
            self._health.record_failure(result.provider)

        logger.info(
            f"[inference] task={task_type} success={result.success} "
            f"retries={result.retries} duration={result.duration_seconds}s"
        )
        if not result.success:
            logger.warning(f"[inference] task={task_type} error={result.error}")

        return result
