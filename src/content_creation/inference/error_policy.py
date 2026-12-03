"""Four-Class Error Policy Taxonomy and Guided Repair for LLM Pipelines."""

import json
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional, Union

logger = logging.getLogger(__name__)


class ErrorPolicyClass(str, Enum):
    """Explicit four-class taxonomy for inference and synthesis failures."""

    TRANSIENT = "transient"
    SCHEMA_REPAIR = "schema_repair"
    QUALITY_REVISION = "quality_revision"
    PERMANENT_GATE = "permanent_gate"


@dataclass
class ErrorPolicyDecision:
    """Actionable routing decision for an observed error."""

    policy_class: ErrorPolicyClass
    should_retry: bool
    max_retries: int
    backoff_type: str
    fallback_action: str
    description: str
    error_message: str
    suggested_repair_prompt: Optional[str] = None
    context: Dict[str, Any] = field(default_factory=dict)


def classify_error(
    exc: Union[Exception, str, Dict[str, Any]],
    context: Optional[Dict[str, Any]] = None,
) -> ErrorPolicyDecision:
    """Classify an error or failure into one of the four strict policy classes.

    Class 1: Transient Transport / Quota (429, 503, timeouts, connection drops)
      -> Exponential backoff + jitter -> fallback model/provider. (max 3 retries)

    Class 2: Schema / Structured Output (ValidationError, malformed JSON)
      -> Guided repair retry feeding the exact validation error back. (max 2 retries)

    Class 3: Quality / Grounding Rejection (cliché found, citation invalid, ungrounded)
      -> Bounded revision loop. (max 2 revisions, then escalate to human review)

    Class 4: Permanent / Config / Gate (missing API key, auth failure, safety block, invalid enum)
      -> Zero retries, fail fast with a structured error record.

    Args:
        exc: Exception instance, string error message, or error dict.
        context: Optional diagnostic metadata (e.g. prompt, raw_output, stage).

    Returns:
        Structured ErrorPolicyDecision.
    """
    ctx = context or {}
    err_msg = ""
    err_type_name = ""

    if isinstance(exc, Exception):
        err_msg = str(exc)
        err_type_name = type(exc).__name__
    elif isinstance(exc, dict):
        err_msg = str(exc.get("message") or exc.get("error") or exc)
        err_type_name = str(exc.get("type", "ErrorDict"))
    else:
        err_msg = str(exc)
        err_type_name = "StringError"

    lower_msg = err_msg.lower()
    lower_type = err_type_name.lower()

    # 1. Check for Permanent / Config / Gate Errors (Class 4)
    if (
        "api key not found" in lower_msg
        or "unauthorized" in lower_msg
        or "authentication" in lower_msg
        or "auth" in lower_type
        or "forbidden" in lower_msg
        or "safety" in lower_msg
        or "harmful" in lower_msg
        or "blocked by safety policy" in lower_msg
        or "invalid enum" in lower_msg
        or "unpinned" in lower_msg
        or "budget exceeded" in lower_msg
    ):
        return ErrorPolicyDecision(
            policy_class=ErrorPolicyClass.PERMANENT_GATE,
            should_retry=False,
            max_retries=0,
            backoff_type="none",
            fallback_action="fail_fast",
            description="Permanent configuration, security, authorization, or gate violation.",
            error_message=err_msg,
            context=ctx,
        )

    # 2. Check for Schema / Structured Output Errors (Class 2)
    is_json_error = (
        "jsondecodeerror" in lower_type
        or "json" in lower_msg
        and (
            "decode" in lower_msg
            or "unterminated" in lower_msg
            or "expecting" in lower_msg
        )
    )
    is_validation_error = (
        "validationerror" in lower_type
        or "validation error" in lower_msg
        or "field required" in lower_msg
        or "value is not a valid" in lower_msg
    )

    if is_json_error or is_validation_error:
        raw_output = str(ctx.get("raw_output", ""))
        repair_prompt = None
        if raw_output:
            repair_prompt = build_guided_repair_prompt(
                original_prompt=str(ctx.get("prompt", "")),
                raw_output=raw_output,
                validation_error=err_msg,
            )

        return ErrorPolicyDecision(
            policy_class=ErrorPolicyClass.SCHEMA_REPAIR,
            should_retry=True,
            max_retries=2,
            backoff_type="guided_repair",
            fallback_action="schema_feedback",
            description="Schema or malformed JSON output requiring targeted guided repair.",
            error_message=err_msg,
            suggested_repair_prompt=repair_prompt,
            context=ctx,
        )

    # 3. Check for Quality / Grounding / Gate Rejections (Class 3)
    if (
        "groundedness" in lower_msg
        or "cliché" in lower_msg
        or "cliche" in lower_msg
        or "carousel cta" in lower_msg
        or "invalid citation" in lower_msg
        or "quality gate" in lower_msg
        or "critic rejected" in lower_msg
        or "revision needed" in lower_msg
    ):
        return ErrorPolicyDecision(
            policy_class=ErrorPolicyClass.QUALITY_REVISION,
            should_retry=True,
            max_retries=2,
            backoff_type="bounded_revision",
            fallback_action="human_escalation",
            description="Content quality or evidence citation rejection within bounded revision limit.",
            error_message=err_msg,
            context=ctx,
        )

    # 4. Check for Transient Transport / Quota Errors (Class 1)
    is_transient = (
        "rate limit" in lower_msg
        or "429" in lower_msg
        or "503" in lower_msg
        or "timeout" in lower_msg
        or "timed out" in lower_msg
        or "connection error" in lower_msg
        or "connection reset" in lower_msg
        or "temporary failure" in lower_msg
        or "overloaded" in lower_msg
        or "resource_exhausted" in lower_msg
        or "server_error" in lower_msg
    )

    if is_transient:
        return ErrorPolicyDecision(
            policy_class=ErrorPolicyClass.TRANSIENT,
            should_retry=True,
            max_retries=3,
            backoff_type="exponential_jitter",
            fallback_action="fallback_provider",
            description="Transient network or quota failure eligible for exponential retry and provider fallback.",
            error_message=err_msg,
            context=ctx,
        )

    # Default to permanent fail-fast if unknown to prevent infinite loops
    return ErrorPolicyDecision(
        policy_class=ErrorPolicyClass.PERMANENT_GATE,
        should_retry=False,
        max_retries=0,
        backoff_type="none",
        fallback_action="fail_fast",
        description=f"Unclassified failure: {err_type_name}",
        error_message=err_msg,
        context=ctx,
    )


def build_guided_repair_prompt(
    original_prompt: str,
    raw_output: str,
    validation_error: str,
) -> str:
    """Construct an explicit schema repair prompt feeding the exact validation error back to the LLM."""
    return (
        "--- SCHEMA REPAIR INSTRUCTION ---\n"
        "Your previous response failed structured JSON validation.\n\n"
        f"Validation Error Details:\n{validation_error.strip()}\n\n"
        f"Your Previous Output:\n{raw_output.strip()}\n\n"
        "Original Task Prompt:\n"
        f"{original_prompt.strip()}\n\n"
        "CRITICAL INSTRUCTIONS:\n"
        "1. Fix the exact fields and JSON formatting issues noted above.\n"
        "2. Return ONLY a single valid JSON object.\n"
        "3. Do NOT include commentary, markdown explanations, or surrounding text.\n"
    )
