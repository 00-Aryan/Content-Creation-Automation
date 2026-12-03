"""Unit tests for the 4-class error policy and SQLite TokenBudgetGuard."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from content_creation.inference.error_policy import (
    ErrorPolicyClass,
    ErrorPolicyDecision,
    build_guided_repair_prompt,
    classify_error,
)
from content_creation.inference.token_budget import (
    TokenBudgetExceededError,
    TokenBudgetGuard,
)


@pytest.fixture
def isolated_budget_guard(tmp_path: Path) -> TokenBudgetGuard:
    """Provide an isolated TokenBudgetGuard targeting a temporary SQLite database."""
    db_file = tmp_path / "test_content_factory.db"
    return TokenBudgetGuard(
        db_path=db_file,
        max_tokens_per_topic=1000,
        max_usd_per_run=0.05,
        max_calls_per_stage=3,
    )


# ============================================================================
# 1. Four-Class Error Policy Tests
# ============================================================================


def test_classify_transient_error() -> None:
    """Verify HTTP 429, 503, and timeouts route to TRANSIENT policy."""
    err_429 = Exception("Rate limit exceeded: 429 Too Many Requests")
    decision = classify_error(err_429)

    assert decision.policy_class == ErrorPolicyClass.TRANSIENT
    assert decision.should_retry is True
    assert decision.max_retries == 3
    assert decision.backoff_type == "exponential_jitter"
    assert decision.fallback_action == "fallback_provider"


def test_classify_schema_repair_error() -> None:
    """Verify JSON decode and schema validation errors route to SCHEMA_REPAIR policy."""
    err_json = "JSONDecodeError: Expecting ',' delimiter: line 1 column 45 (char 44)"
    decision = classify_error(
        err_json,
        context={"prompt": "Original prompt", "raw_output": "{bad json"},
    )

    assert decision.policy_class == ErrorPolicyClass.SCHEMA_REPAIR
    assert decision.should_retry is True
    assert decision.max_retries == 2
    assert decision.backoff_type == "guided_repair"
    assert decision.fallback_action == "schema_feedback"
    assert decision.suggested_repair_prompt is not None
    assert "SCHEMA REPAIR INSTRUCTION" in decision.suggested_repair_prompt
    assert "{bad json" in decision.suggested_repair_prompt


def test_classify_quality_revision_error() -> None:
    """Verify quality gate rejections route to QUALITY_REVISION policy."""
    err_quality = Exception(
        "Deterministic quality gate failed: Banned clichés found: ['delve', 'revolutionary']"
    )
    decision = classify_error(err_quality)

    assert decision.policy_class == ErrorPolicyClass.QUALITY_REVISION
    assert decision.should_retry is True
    assert decision.max_retries == 2
    assert decision.backoff_type == "bounded_revision"
    assert decision.fallback_action == "human_escalation"


def test_classify_permanent_gate_error() -> None:
    """Verify missing API key and authorization errors fail fast with zero retries."""
    err_auth = ValueError("API key not found for provider 'gemini'")
    decision = classify_error(err_auth)

    assert decision.policy_class == ErrorPolicyClass.PERMANENT_GATE
    assert decision.should_retry is False
    assert decision.max_retries == 0
    assert decision.backoff_type == "none"
    assert decision.fallback_action == "fail_fast"


def test_build_guided_repair_prompt() -> None:
    """Verify guided repair prompt formatting."""
    prompt = build_guided_repair_prompt(
        original_prompt="Generate strategist output",
        raw_output='{"pain_point": "missing quote}',
        validation_error="Unterminated string starting at line 1 column 16",
    )
    assert "Unterminated string starting at line 1 column 16" in prompt
    assert '{"pain_point": "missing quote}' in prompt
    assert "Generate strategist output" in prompt
    assert "Return ONLY a single valid JSON object" in prompt


# ============================================================================
# 2. TokenBudgetGuard & SQLite Ledger Tests
# ============================================================================


def test_token_budget_guard_records_and_aggregates(
    isolated_budget_guard: TokenBudgetGuard,
) -> None:
    """Verify recording token ledger records and aggregating usage."""
    guard = isolated_budget_guard

    seq1 = guard.record_usage(
        run_id="run_100",
        topic_id="top_100",
        stage="strategist",
        attempt=1,
        model="gemini-2.5-pro",
        prompt_tokens=200,
        completion_tokens=100,
        est_cost_usd=0.001,
        latency_ms=450.0,
    )
    assert seq1 > 0

    seq2 = guard.record_usage(
        run_id="run_100",
        topic_id="top_100",
        stage="writer",
        attempt=1,
        model="gemini-2.5-pro",
        prompt_tokens=300,
        completion_tokens=150,
        est_cost_usd=0.002,
        latency_ms=620.0,
    )
    assert seq2 > seq1  # Monotonic ordering

    topic_usage = guard.get_topic_usage("top_100")
    assert topic_usage["prompt_tokens"] == 500
    assert topic_usage["completion_tokens"] == 250
    assert topic_usage["total_tokens"] == 750
    assert topic_usage["calls"] == 2
    assert abs(topic_usage["cost_usd"] - 0.003) < 1e-5

    run_usage = guard.get_run_usage("run_100")
    assert run_usage["total_tokens"] == 750
    assert run_usage["calls"] == 2


def test_token_budget_guard_trips_token_ceiling(
    isolated_budget_guard: TokenBudgetGuard,
) -> None:
    """Verify guard trips TokenBudgetExceededError when topic tokens exceed limit."""
    guard = isolated_budget_guard  # max_tokens_per_topic = 1000

    guard.record_usage(
        run_id="run_1",
        topic_id="top_tokens",
        stage="strategist",
        attempt=1,
        model="gemini-2.5-pro",
        prompt_tokens=600,
        completion_tokens=300,  # total 900
    )

    # Incoming request estimated at 200 tokens -> 900 + 200 = 1100 > 1000 limit
    with pytest.raises(TokenBudgetExceededError) as exc_info:
        guard.check_budget(
            run_id="run_1",
            topic_id="top_tokens",
            stage="writer",
            est_prompt_tokens=200,
        )
    assert "Token budget exceeded for topic 'top_tokens'" in str(exc_info.value)


def test_token_budget_guard_trips_cost_ceiling(
    isolated_budget_guard: TokenBudgetGuard,
) -> None:
    """Verify guard trips TokenBudgetExceededError when run USD cost exceeds limit."""
    guard = isolated_budget_guard  # max_usd_per_run = 0.05

    guard.record_usage(
        run_id="run_costly",
        topic_id="top_c",
        stage="strategist",
        attempt=1,
        model="gemini-2.5-pro",
        prompt_tokens=100,
        completion_tokens=50,
        est_cost_usd=0.06,  # exceeds 0.05
    )

    with pytest.raises(TokenBudgetExceededError) as exc_info:
        guard.check_budget(
            run_id="run_costly",
            topic_id="top_c",
            stage="writer",
        )
    assert "USD cost budget exceeded for run 'run_costly'" in str(exc_info.value)


def test_token_budget_guard_trips_stage_calls_ceiling(
    isolated_budget_guard: TokenBudgetGuard,
) -> None:
    """Verify guard trips TokenBudgetExceededError when stage calls exceed limit."""
    guard = isolated_budget_guard  # max_calls_per_stage = 3

    for attempt in range(1, 4):
        guard.record_usage(
            run_id="run_calls",
            topic_id="top_stage",
            stage="strategist",
            attempt=attempt,
            model="gemini-2.5-flash",
            prompt_tokens=50,
            completion_tokens=25,
            est_cost_usd=0.0001,
        )

    # 4th call should be blocked
    with pytest.raises(TokenBudgetExceededError) as exc_info:
        guard.check_budget(
            run_id="run_calls",
            topic_id="top_stage",
            stage="strategist",
        )
    assert "Maximum calls exceeded for stage 'strategist'" in str(exc_info.value)
