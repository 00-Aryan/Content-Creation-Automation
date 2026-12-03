"""Shared pytest safeguards."""

import pytest


@pytest.fixture(autouse=True)
def no_real_llm_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests from spending the developer's real API quota via .env."""
    for key in (
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "OPENROUTER_API_KEY",
        "GROQ_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
