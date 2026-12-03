"""Structured error models for the inference layer."""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class ErrorCategory(Enum):
    """Provider-agnostic error classification."""

    RATE_LIMIT = "rate_limit"
    AUTH = "auth"
    INVALID_REQUEST = "invalid_request"
    SERVER_ERROR = "server_error"
    NETWORK = "network"
    UNKNOWN = "unknown"


@dataclass
class ProviderError:
    """Normalized provider error representation.

    Providers translate their specific exceptions into this structure
    so RetryManager can make decisions without provider-specific knowledge.
    """

    message: str
    retryable: bool
    status_code: Optional[int] = None
    category: ErrorCategory = ErrorCategory.UNKNOWN
    raw_error: Optional[str] = None


class ProviderQuotaError(RuntimeError):
    """Raised when a provider's rate limit or free-tier quota stops generation."""


class ProviderUnavailableError(RuntimeError):
    """Raised when no configured model can produce a usable response."""


class ProviderInvalidResponseError(RuntimeError):
    """Raised when a model reply still breaks the required JSON contract after one repair."""


def quota_error_message(error: ProviderError) -> str:
    """Build the operator-facing message for a 429 without exposing the raw payload."""
    raw = error.raw_error or ""
    if "PerDay" in raw:
        return "Gemini daily free quota limit reached (429). Try again after it resets."
    wait = re.search(r"retryDelay['\"]?\s*:\s*['\"]?(\d+)", raw)
    timing = (
        f"Try again in about {wait.group(1)} seconds."
        if wait
        else "Wait a minute and try again."
    )
    return f"Gemini rate limit reached (429). {timing}"
