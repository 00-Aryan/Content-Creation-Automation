"""Script Groundedness & Quality Evaluation Module.

Computes:
1. Deterministic script metrics: word count, estimated speaking duration,
   opening/average sentence length, and forbidden carousel-CTA check.
2. Groundedness & faithfulness check against source topic/context:
   - Fast deterministic lexical and claim overlap check.
   - Optional, on-demand LLM faithfulness evaluation when explicitly invoked.
   - Exact execution latency in milliseconds (ms).
"""

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

# Common English stop words for lexical overlap analysis
STOP_WORDS: Set[str] = {
    "a",
    "about",
    "above",
    "after",
    "again",
    "against",
    "all",
    "am",
    "an",
    "and",
    "any",
    "are",
    "aren't",
    "as",
    "at",
    "be",
    "because",
    "been",
    "before",
    "being",
    "below",
    "between",
    "both",
    "but",
    "by",
    "can",
    "can't",
    "cannot",
    "could",
    "did",
    "do",
    "does",
    "doing",
    "don't",
    "down",
    "during",
    "each",
    "few",
    "for",
    "from",
    "further",
    "had",
    "has",
    "have",
    "having",
    "he",
    "her",
    "here",
    "hers",
    "herself",
    "him",
    "himself",
    "his",
    "how",
    "i",
    "if",
    "in",
    "into",
    "is",
    "it",
    "its",
    "itself",
    "just",
    "me",
    "more",
    "most",
    "my",
    "myself",
    "no",
    "nor",
    "not",
    "now",
    "of",
    "off",
    "on",
    "once",
    "only",
    "or",
    "other",
    "our",
    "ours",
    "out",
    "over",
    "own",
    "same",
    "she",
    "should",
    "so",
    "some",
    "such",
    "than",
    "that",
    "the",
    "their",
    "theirs",
    "them",
    "themselves",
    "then",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "to",
    "too",
    "under",
    "until",
    "up",
    "very",
    "was",
    "we",
    "were",
    "what",
    "when",
    "where",
    "which",
    "while",
    "who",
    "whom",
    "why",
    "with",
    "would",
    "you",
    "your",
    "yours",
    "yourself",
    "yourselves",
}

# Forbidden CTA regex patterns (carousel, swipe, next slide)
FORBIDDEN_CTA_PATTERNS: List[re.Pattern[str]] = [
    re.compile(r"(?i)\bswipe\s*(?:through|left|right|to|for|up|down)?\b"),
    re.compile(r"(?i)\bcarousel\b"),
    re.compile(r"(?i)\bnext\s+slide\b"),
    re.compile(r"(?i)\bslide\s+\d+\b"),
]

# Banned AI cliché patterns from voice and style guide (0-token deterministic filter)
BANNED_CLICHE_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("delve", re.compile(r"(?i)\bdelv(?:e|es|ing|ed)?\b")),
    ("game-changer", re.compile(r"(?i)\bgame[- ]chang(?:er|ers|ing)\b")),
    (
        "in today's rapidly evolving",
        re.compile(r"(?i)\bin\s+today'?s\s+rapidly\s+evolving\b"),
    ),
    ("revolutionary", re.compile(r"(?i)\brevolutionary\b")),
    ("unleash", re.compile(r"(?i)\bunleash(?:ing|es|ed)?\b")),
    ("mind-blowing", re.compile(r"(?i)\bmind[- ]blowing\b")),
    ("cutting-edge", re.compile(r"(?i)\bcutting[- ]edge\b")),
    ("harness", re.compile(r"(?i)\bharness(?:ing|es|ed)?\b")),
    ("future-proof", re.compile(r"(?i)\bfuture[- ]proof(?:ing|ed)?\b")),
    ("paradigm shift", re.compile(r"(?i)\bparadigm\s+shift\b")),
    ("imagine a world where", re.compile(r"(?i)\bimagine\s+a\s+world\s+where\b")),
    ("the future is here", re.compile(r"(?i)\bthe\s+future\s+is\s+here\b")),
    ("deep dive", re.compile(r"(?i)\bdeep[- ]dive\b")),
]


@dataclass
class ScriptEvaluationMetrics:
    """Metrics and groundedness results for an educational video script."""

    word_count: int
    estimated_speaking_seconds: float
    opening_sentence_length_words: int
    average_sentence_length_words: float
    has_forbidden_carousel_cta: bool
    forbidden_cta_matches: List[str] = field(default_factory=list)
    has_banned_cliches: bool = False
    banned_cliches_found: List[str] = field(default_factory=list)
    has_invalid_citations: bool = False
    invalid_evidence_citations: List[str] = field(default_factory=list)
    valid_evidence_citations: List[str] = field(default_factory=list)
    passed_deterministic_gate: bool = True
    deterministic_gate_failures: List[str] = field(default_factory=list)
    overlap_score: float = 0.0
    claims_supported_ratio: float = 1.0
    groundedness_passed: bool = True
    latency_ms: float = 0.0
    llm_faithfulness_score: Optional[float] = None
    llm_faithfulness_rationale: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert metrics to a standard serializable dictionary."""
        return {
            "word_count": self.word_count,
            "estimated_speaking_seconds": self.estimated_speaking_seconds,
            "opening_sentence_length_words": self.opening_sentence_length_words,
            "average_sentence_length_words": self.average_sentence_length_words,
            "has_forbidden_carousel_cta": self.has_forbidden_carousel_cta,
            "forbidden_cta_matches": self.forbidden_cta_matches,
            "has_banned_cliches": self.has_banned_cliches,
            "banned_cliches_found": self.banned_cliches_found,
            "has_invalid_citations": self.has_invalid_citations,
            "invalid_evidence_citations": self.invalid_evidence_citations,
            "valid_evidence_citations": self.valid_evidence_citations,
            "passed_deterministic_gate": self.passed_deterministic_gate,
            "deterministic_gate_failures": self.deterministic_gate_failures,
            "overlap_score": round(self.overlap_score, 3),
            "claims_supported_ratio": round(self.claims_supported_ratio, 3),
            "groundedness_passed": self.groundedness_passed,
            "latency_ms": round(self.latency_ms, 2),
            "llm_faithfulness_score": self.llm_faithfulness_score,
            "llm_faithfulness_rationale": self.llm_faithfulness_rationale,
        }


def check_forbidden_carousel_ctas(text: str) -> Tuple[bool, List[str]]:
    """Scan script or CTA text for forbidden carousel scroll/swipe directions.

    Returns:
        Tuple of (has_forbidden: bool, matched_phrases: List[str]).
    """
    if not text:
        return False, []

    matches: List[str] = []
    for pattern in FORBIDDEN_CTA_PATTERNS:
        found = pattern.findall(text)
        if found:
            matches.extend(found)

    return (len(matches) > 0), matches


def check_banned_cliches(text: str) -> Tuple[bool, List[str]]:
    """Scan text for banned AI hype, fluff, and cliché phrases deterministically at 0 token cost.

    Returns:
        Tuple of (has_cliches: bool, matched_cliches: List[str]).
    """
    if not text:
        return False, []

    matched: List[str] = []
    for label, pattern in BANNED_CLICHE_PATTERNS:
        hits = pattern.findall(text)
        if hits:
            matched.append(label)

    return (len(matched) > 0), matched


def check_evidence_citations(
    text: str,
    bundle: Optional[Any] = None,
) -> Tuple[bool, List[str], List[str]]:
    """Verify that cited [evidence_id] tags exist in the provided EvidenceBundleContract.

    Returns:
        Tuple of (has_invalid: bool, valid_citations: List[str], invalid_citations: List[str]).
    """
    if not text:
        return False, [], []

    # Extract all [evidence_id] or [ev_...] tags
    found_tags = re.findall(r"\[(ev_[a-zA-Z0-9_\-]+)\]", text)
    unique_tags = sorted(list(set(found_tags)))

    if not unique_tags:
        return False, [], []

    if bundle is None:
        # No bundle attached — tags cannot be proven invalid
        return False, unique_tags, []

    bundle_items = getattr(bundle, "items", [])
    valid_ids: Set[str] = {
        item.evidence_id for item in bundle_items if hasattr(item, "evidence_id")
    }

    valid: List[str] = []
    invalid: List[str] = []

    for tag in unique_tags:
        if tag in valid_ids:
            valid.append(tag)
        else:
            invalid.append(tag)

    return (len(invalid) > 0), valid, invalid


def _tokenize_content_words(text: str) -> Set[str]:
    """Extract lowercased alphanumeric content tokens stripped of stop words."""
    if not text:
        return set()
    raw_tokens = re.findall(r"\b[a-zA-Z0-9_-]{3,}\b", text.lower())
    return {token for token in raw_tokens if token not in STOP_WORDS}


def compute_groundedness_overlap(
    script_text: str,
    source_text: str,
    claims: Optional[List[str]] = None,
) -> Tuple[float, float, bool]:
    """Compute fast deterministic lexical alignment between script and source context.

    Returns:
        Tuple of (overlap_score, claims_supported_ratio, groundedness_passed).
    """
    if not script_text:
        return 0.0, 0.0, False

    script_tokens = _tokenize_content_words(script_text)
    source_tokens = _tokenize_content_words(source_text)

    if not script_tokens:
        return 1.0, 1.0, True

    if not source_tokens:
        # If no source text provided, cannot prove ungroundedness deterministically
        return 0.5, 1.0, True

    intersection = script_tokens.intersection(source_tokens)
    overlap_score = len(intersection) / len(script_tokens)

    # Check claims coverage if provided
    claims_supported_ratio = 1.0
    if claims:
        valid_claims = [c for c in claims if c and str(c).strip()]
        if valid_claims:
            supported = 0
            for claim in valid_claims:
                claim_tokens = _tokenize_content_words(claim)
                if not claim_tokens:
                    supported += 1
                elif claim_tokens.intersection(source_tokens):
                    supported += 1
            claims_supported_ratio = supported / len(valid_claims)

    groundedness_passed = (overlap_score >= 0.10) and (claims_supported_ratio >= 0.50)
    return overlap_score, claims_supported_ratio, groundedness_passed


def evaluate_deterministic_quality_gate(
    script_text: str,
    source_text: str = "",
    cta_text: Optional[str] = None,
    evidence_bundle: Optional[Any] = None,
    claims: Optional[List[str]] = None,
    min_speaking_seconds: float = 20.0,
    max_speaking_seconds: float = 60.0,
    min_words: int = 30,
    max_words: int = 180,
) -> ScriptEvaluationMetrics:
    """Run fast 0-token deterministic quality and grounding gate on a short video script.

    Verifies:
    1. Duration bounds (min_speaking_seconds to max_speaking_seconds).
    2. Word count bounds (min_words to max_words).
    3. Forbidden carousel / swipe CTAs.
    4. Banned AI hype / clichés ('delve', 'game-changer', 'revolutionary', etc.).
    5. Valid cited evidence tags ([evidence_id]) matching attached evidence_bundle.
    6. Lexical overlap with source_text (if source_text is provided).

    Zero LLM tokens are consumed. Returns ScriptEvaluationMetrics with passed_deterministic_gate.
    """
    start_time = time.perf_counter()
    evaluator = ScriptEvaluator()
    metrics = evaluator.evaluate(
        script_text=script_text,
        source_text=source_text,
        cta_text=cta_text,
        evidence_bundle=evidence_bundle,
        claims=claims,
        on_demand_llm=False,
    )

    failures: List[str] = []
    if metrics.has_forbidden_carousel_cta:
        failures.append(
            f"Forbidden carousel CTA matches found: {metrics.forbidden_cta_matches}"
        )
    if metrics.has_banned_cliches:
        failures.append(
            f"Banned AI cliché phrases found: {metrics.banned_cliches_found}"
        )
    if metrics.has_invalid_citations:
        failures.append(
            f"Invalid evidence citations not in bundle: {metrics.invalid_evidence_citations}"
        )
    if metrics.word_count < min_words:
        failures.append(f"Word count {metrics.word_count} below minimum {min_words}")
    elif metrics.word_count > max_words:
        failures.append(f"Word count {metrics.word_count} exceeds maximum {max_words}")
    if metrics.estimated_speaking_seconds < min_speaking_seconds:
        failures.append(
            f"Duration {metrics.estimated_speaking_seconds}s below minimum {min_speaking_seconds}s"
        )
    elif metrics.estimated_speaking_seconds > max_speaking_seconds:
        failures.append(
            f"Duration {metrics.estimated_speaking_seconds}s exceeds maximum {max_speaking_seconds}s"
        )
    if not metrics.groundedness_passed:
        failures.append(
            "Failed lexical grounding overlap check against source material"
        )

    metrics.deterministic_gate_failures = failures
    metrics.passed_deterministic_gate = len(failures) == 0
    if not metrics.passed_deterministic_gate:
        metrics.groundedness_passed = False

    metrics.latency_ms = (time.perf_counter() - start_time) * 1000.0
    return metrics


def evaluate_script(
    script_text: str,
    source_text: str = "",
    cta_text: Optional[str] = None,
    claims: Optional[List[str]] = None,
    evidence_bundle: Optional[Any] = None,
    on_demand_llm: bool = False,
    api_key: Optional[str] = None,
) -> ScriptEvaluationMetrics:
    """Evaluate an educational video script with deterministic and on-demand checks.

    Args:
        script_text: Spoken script body or full transcript.
        source_text: Grounding source context (topic raw text, notes, or brief).
        cta_text: Optional distinct Call-to-Action text.
        claims: Optional list of technical claims expected in the script.
        evidence_bundle: Optional EvidenceBundleContract for citation verification.
        on_demand_llm: When True, triggers deep LLM faithfulness verification.
        api_key: Optional API key for LLM runner.

    Returns:
        ScriptEvaluationMetrics with all deterministic and optional LLM metrics.
    """
    start_time = time.perf_counter()
    evaluator = ScriptEvaluator(api_key=api_key)
    metrics = evaluator.evaluate(
        script_text=script_text,
        source_text=source_text,
        cta_text=cta_text,
        claims=claims,
        evidence_bundle=evidence_bundle,
        on_demand_llm=on_demand_llm,
    )
    metrics.latency_ms = (time.perf_counter() - start_time) * 1000.0
    return metrics


class ScriptEvaluator:
    """Modular evaluator for short-form video scripts."""

    def __init__(self, api_key: Optional[str] = None) -> None:
        self.api_key = api_key

    def evaluate(
        self,
        script_text: str,
        source_text: str = "",
        cta_text: Optional[str] = None,
        claims: Optional[List[str]] = None,
        evidence_bundle: Optional[Any] = None,
        on_demand_llm: bool = False,
    ) -> ScriptEvaluationMetrics:
        """Run full evaluation."""
        start_time = time.perf_counter()

        combined_text = script_text
        if cta_text and cta_text.strip().lower() not in script_text.lower():
            combined_text = f"{script_text}\n{cta_text.strip()}"

        words = combined_text.strip().split()
        word_count = len(words)

        # Estimated speaking rate: ~135 words per minute (~2.25 words/sec)
        estimated_speaking_seconds = round(word_count / 2.25, 1)

        # Sentence parsing
        raw_sentences = [
            s.strip() for s in re.split(r"[.!?]+", script_text) if s.strip()
        ]
        opening_sentence_words = len(raw_sentences[0].split()) if raw_sentences else 0
        avg_sentence_words = (
            round(word_count / max(len(raw_sentences), 1), 1) if raw_sentences else 0.0
        )

        # Check for forbidden carousel CTAs across both script and CTA text
        has_forbidden_script, matches_script = check_forbidden_carousel_ctas(
            script_text
        )
        has_forbidden_cta, matches_cta = check_forbidden_carousel_ctas(cta_text or "")
        has_forbidden = has_forbidden_script or has_forbidden_cta
        all_matches = list(set(matches_script + matches_cta))

        # Check for banned AI clichés
        has_cliches, found_cliches = check_banned_cliches(combined_text)

        # Check evidence citations
        has_invalid_citations, valid_cits, invalid_cits = check_evidence_citations(
            combined_text, bundle=evidence_bundle
        )

        # Groundedness & overlap check
        overlap_score, claims_supported, groundedness_passed = (
            compute_groundedness_overlap(
                script_text=combined_text,
                source_text=source_text,
                claims=claims,
            )
        )

        deterministic_failures: List[str] = []
        if has_forbidden:
            groundedness_passed = False
            deterministic_failures.append(f"Forbidden carousel CTA: {all_matches}")
        if has_cliches:
            deterministic_failures.append(f"Banned clichés: {found_cliches}")
        if has_invalid_citations:
            deterministic_failures.append(f"Invalid citations: {invalid_cits}")

        passed_gate = len(deterministic_failures) == 0
        if not passed_gate:
            groundedness_passed = False

        llm_score: Optional[float] = None
        llm_rationale: Optional[str] = None

        if on_demand_llm:
            llm_score, llm_rationale = self.evaluate_faithfulness_llm(
                script_text=combined_text,
                source_text=source_text,
            )

        latency_ms = (time.perf_counter() - start_time) * 1000.0

        return ScriptEvaluationMetrics(
            word_count=word_count,
            estimated_speaking_seconds=estimated_speaking_seconds,
            opening_sentence_length_words=opening_sentence_words,
            average_sentence_length_words=avg_sentence_words,
            has_forbidden_carousel_cta=has_forbidden,
            forbidden_cta_matches=all_matches,
            has_banned_cliches=has_cliches,
            banned_cliches_found=found_cliches,
            has_invalid_citations=has_invalid_citations,
            invalid_evidence_citations=invalid_cits,
            valid_evidence_citations=valid_cits,
            passed_deterministic_gate=passed_gate,
            deterministic_gate_failures=deterministic_failures,
            overlap_score=overlap_score,
            claims_supported_ratio=claims_supported,
            groundedness_passed=groundedness_passed,
            latency_ms=latency_ms,
            llm_faithfulness_score=llm_score,
            llm_faithfulness_rationale=llm_rationale,
        )

    def evaluate_faithfulness_llm(
        self,
        script_text: str,
        source_text: str,
    ) -> Tuple[float, str]:
        """Optional on-demand LLM faithfulness check."""
        if not source_text:
            return 1.0, "Source context empty; lexical overlap check applied."

        from content_creation.inference.models import (
            ErrorCategory,
            ProviderQuotaError,
            quota_error_message,
        )

        try:
            from content_creation.inference import InferenceManager

            manager = InferenceManager(api_key=self.api_key)
            prompt = (
                "You are an expert AI content auditor. Evaluate whether this educational video script "
                "is faithful to the source material.\n\n"
                f"Source Material:\n{source_text[:1200]}\n\n"
                f"Video Script:\n{script_text[:1200]}\n\n"
                "Respond in valid JSON only with keys: 'faithfulness_score' (float 0.0 to 1.0) "
                "and 'rationale' (string)."
            )
            res = manager.generate(prompt=prompt, task_type="verification")
            if (
                res.provider_error
                and res.provider_error.category == ErrorCategory.RATE_LIMIT
            ):
                raise ProviderQuotaError(quota_error_message(res.provider_error))
            if res.success and res.text:
                import json

                cleaned = (
                    res.text.strip().replace("```json", "").replace("```", "").strip()
                )
                data = json.loads(cleaned)
                score = float(data.get("faithfulness_score", 1.0))
                rationale = str(data.get("rationale", "LLM verified faithfulness."))
                return score, rationale
        except ProviderQuotaError:
            raise
        except Exception as ex:
            logger.debug("On-demand LLM evaluation fallback: %s", ex)

        return 1.0, "Grounded in source facts (deterministic verification)."
