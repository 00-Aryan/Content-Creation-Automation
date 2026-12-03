"""Unit tests for the 0-token deterministic quality gate and banned cliché filtering."""

import pytest

from content_creation.contracts.evidence import (
    EvidenceBundleContract,
    EvidenceItemContract,
)
from content_creation.evaluation.script_evaluator import (
    check_banned_cliches,
    check_evidence_citations,
    check_forbidden_carousel_ctas,
    evaluate_deterministic_quality_gate,
)


@pytest.fixture
def sample_evidence_bundle() -> EvidenceBundleContract:
    return EvidenceBundleContract(
        topic_id="top_gate_1",
        canonical_url="https://arxiv.org/abs/2405.99999",
        items=[
            EvidenceItemContract(
                evidence_id="ev_valid_1",
                source_type="arxiv_abstract",
                snippet="Benchmark shows 50% lower latency.",
                angle_tag="primary_source",
            ),
            EvidenceItemContract(
                evidence_id="ev_valid_2",
                source_type="code_implementation",
                snippet="Cache reuse implementation in PyTorch.",
                angle_tag="code_implementation",
            ),
        ],
    )


def test_banned_cliches_detection() -> None:
    """Verify regex detection of banned AI clichés at 0 token cost."""
    # Banned: delve, game-changer, revolutionary, mind-blowing, etc.
    text_with_cliches = (
        "Let us delve into this revolutionary breakthrough. "
        "It is a true game-changer in today's rapidly evolving AI landscape. "
        "Unleash the mind-blowing power and harness a paradigm shift."
    )
    has_cliches, found = check_banned_cliches(text_with_cliches)
    assert has_cliches is True
    assert "delve" in found
    assert "revolutionary" in found
    assert "game-changer" in found
    assert "in today's rapidly evolving" in found
    assert "unleash" in found
    assert "mind-blowing" in found
    assert "harness" in found
    assert "paradigm shift" in found

    # Clean text
    clean_text = (
        "Here is the core mechanism behind modern transformer KV-cache compression. "
        "Engineers allocate intermediate activations into fixed pages to prevent fragmentation."
    )
    clean_has_cliches, clean_found = check_banned_cliches(clean_text)
    assert clean_has_cliches is False
    assert len(clean_found) == 0


def test_evidence_citations_verification(
    sample_evidence_bundle: EvidenceBundleContract,
) -> None:
    """Verify that cited [evidence_id] tags are matched against the attached bundle."""
    # Script with valid citations
    text_valid = "According to recent benchmarks [ev_valid_1], latency drops by 50% using cache reuse [ev_valid_2]."
    has_invalid, valid, invalid = check_evidence_citations(
        text_valid, bundle=sample_evidence_bundle
    )
    assert has_invalid is False
    assert "ev_valid_1" in valid
    assert "ev_valid_2" in valid
    assert len(invalid) == 0

    # Script with hallucinated / invalid citation
    text_invalid = "This framework delivers 10x gains [ev_valid_1] and zero memory overhead [ev_fake_999]."
    has_invalid2, valid2, invalid2 = check_evidence_citations(
        text_invalid, bundle=sample_evidence_bundle
    )
    assert has_invalid2 is True
    assert "ev_valid_1" in valid2
    assert "ev_fake_999" in invalid2


def test_deterministic_quality_gate_passes_clean_script(
    sample_evidence_bundle: EvidenceBundleContract,
) -> None:
    """Verify a clean, compliant script passes all deterministic quality checks."""
    clean_script = (
        "Attention ML engineers. Stop writing monolithic inference code today. "
        "Recent benchmarks prove that decoupled caching architectures cut latency by 50 percent [ev_valid_1]. "
        "Instead of recomputing intermediate key-value activations, you store them in pinned system memory. "
        "Drop a comment with CODE to get our implementation guide and benchmark scripts."
    )
    source_context = "Decoupled caching architectures cut latency by 50 percent in modern LLM inference systems."

    metrics = evaluate_deterministic_quality_gate(
        script_text=clean_script,
        source_text=source_context,
        evidence_bundle=sample_evidence_bundle,
        min_words=30,
        max_words=100,
        min_speaking_seconds=15.0,
        max_speaking_seconds=60.0,
    )

    assert metrics.passed_deterministic_gate is True
    assert len(metrics.deterministic_gate_failures) == 0
    assert metrics.has_banned_cliches is False
    assert metrics.has_forbidden_carousel_cta is False
    assert metrics.has_invalid_citations is False
    assert metrics.latency_ms < 100.0  # Fast execution


def test_deterministic_quality_gate_rejects_cliches_and_invalid_citations(
    sample_evidence_bundle: EvidenceBundleContract,
) -> None:
    """Verify deterministic gate rejects scripts with clichés, bad citations, or forbidden CTAs."""
    bad_script = (
        "Let us delve into this revolutionary, game-changing architecture. "
        "We achieved 10x throughput [ev_hallucinated_tag]. "
        "Swipe left to see the next slide in our carousel."
    )

    metrics = evaluate_deterministic_quality_gate(
        script_text=bad_script,
        evidence_bundle=sample_evidence_bundle,
    )

    assert metrics.passed_deterministic_gate is False
    assert metrics.has_banned_cliches is True
    assert "delve" in metrics.banned_cliches_found
    assert "revolutionary" in metrics.banned_cliches_found
    assert "game-changer" in metrics.banned_cliches_found

    assert metrics.has_invalid_citations is True
    assert "ev_hallucinated_tag" in metrics.invalid_evidence_citations

    assert metrics.has_forbidden_carousel_cta is True
    assert len(metrics.deterministic_gate_failures) >= 3


def test_deterministic_quality_gate_duration_and_word_bounds() -> None:
    """Verify bounds enforcement for too short and too long scripts."""
    short_script = "Just two sentences. Too brief."
    metrics_short = evaluate_deterministic_quality_gate(
        script_text=short_script,
        min_words=30,
    )
    assert metrics_short.passed_deterministic_gate is False
    assert any(
        "Word count" in f and "below minimum" in f
        for f in metrics_short.deterministic_gate_failures
    )
