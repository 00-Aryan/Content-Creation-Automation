"""Candidate Window Shortlisting & Moment Scorer (Lane 0 / Synthesis).

Implements overlap suppression pre-filtering and deterministic multi-criteria
scoring backed by StrategistCritiqueContract with graceful offline fallback.
"""

import math
from typing import Any, Callable, Sequence

from content_creation.contracts.agency import (
    EvaluationWeightsContract,
    StrategistCritiqueContract,
)
from content_creation.contracts.clipper import CandidateWindowContract

HOOK_KEYWORDS = (
    "why",
    "how",
    "what if",
    "stop",
    "never",
    "always",
    "secret",
    "mistake",
    "truth",
    "actually",
    "insane",
    "turns out",
    "problem",
    "solution",
    "nobody",
    "everyone",
    "reason",
    "key",
    "method",
)

TECHNICAL_TERMS = (
    "model",
    "neural",
    "gradient",
    "transformer",
    "attention",
    "loss",
    "data",
    "compute",
    "weight",
    "layer",
    "parameter",
    "function",
    "system",
    "algorithm",
    "code",
    "benchmark",
    "latency",
    "inference",
    "training",
    "accuracy",
)

DELTA_TERMS = (
    "instead",
    "actually",
    "before",
    "after",
    "result",
    "change",
    "faster",
    "better",
    "difference",
    "solution",
    "however",
    "shift",
    "improvement",
    "breakthrough",
)


def _heuristic_window_signal(window: CandidateWindowContract) -> float:
    """Compute an initial salience score for overlap suppression ordering."""
    text_lower = window.transcript_text.lower()

    # Pacing score: optimal short-form rate is ~2.0 - 3.2 words/sec
    wps = window.words_per_second
    if 2.0 <= wps <= 3.2:
        pacing_score = 3.0
    elif 1.5 <= wps <= 4.0:
        pacing_score = 2.0
    else:
        pacing_score = 1.0

    hook_matches = sum(1 for kw in HOOK_KEYWORDS if kw in text_lower)
    has_question = 1.5 if "?" in window.transcript_text else 0.0

    wc = window.word_count
    wc_score = 2.0 if 70 <= wc <= 220 else 1.0

    tech_matches = sum(1 for kw in TECHNICAL_TERMS if kw in text_lower)

    return (
        pacing_score
        + min(hook_matches * 0.5, 4.0)
        + has_question
        + wc_score
        + min(tech_matches * 0.4, 3.0)
    )


def shortlist_candidate_windows(
    windows: Sequence[CandidateWindowContract],
    max_candidates: int = 12,
) -> list[CandidateWindowContract]:
    """Pre-filter and suppress overlapping windows to extract diverse, high-signal candidates.

    Uses greedy overlap suppression: selects windows in descending order of
    heuristic signal score, rejecting any candidate that overlaps significantly
    (> 15s or > 25% of the shorter window duration) with already selected windows.
    """
    if len(windows) <= max_candidates:
        return list(windows)

    # Score each window and sort descending
    scored = [(w, _heuristic_window_signal(w)) for w in windows]
    scored.sort(key=lambda item: item[1], reverse=True)

    selected: list[CandidateWindowContract] = []
    for candidate, _ in scored:
        if len(selected) >= max_candidates:
            break

        overlaps = False
        for s in selected:
            overlap_sec = max(
                0.0,
                min(candidate.end_second, s.end_second)
                - max(candidate.start_second, s.start_second),
            )
            shorter_dur = min(
                candidate.end_second - candidate.start_second,
                s.end_second - s.start_second,
            )
            if overlap_sec > 15.0 or (
                shorter_dur > 0 and (overlap_sec / shorter_dur) > 0.25
            ):
                overlaps = True
                break

        if not overlaps:
            selected.append(candidate)

    # Return selected sorted chronologically
    selected.sort(key=lambda w: w.start_second)
    return selected


class MomentScorer:
    """Evaluates candidate transcript windows along retention and viral dimensions."""

    def __init__(
        self,
        default_weights: EvaluationWeightsContract | None = None,
        approval_threshold: float = 7.5,
    ) -> None:
        self.weights = default_weights or EvaluationWeightsContract()
        self.approval_threshold = approval_threshold

    def score_window(
        self,
        window: CandidateWindowContract,
        weights: EvaluationWeightsContract | None = None,
        llm_runner: Callable[[str], dict[str, Any]] | None = None,
    ) -> tuple[StrategistCritiqueContract, bool]:
        """Score a single candidate window with optional LLM runner and offline heuristic fallback.

        Returns:
            tuple[StrategistCritiqueContract, bool]: (critique, used_fallback)
        """
        applied_w = weights or self.weights

        if llm_runner is not None:
            try:
                prompt = (
                    f"Evaluate candidate window {window.window_id} ({window.start_second:.1f}s-{window.end_second:.1f}s):\n"
                    f"{window.transcript_text}\n"
                    f"Word count: {window.word_count}, WPS: {window.words_per_second:.2f}"
                )
                res = llm_runner(prompt)
                if isinstance(res, dict) and "hook_tension_score" in res:
                    critique = StrategistCritiqueContract.from_scores(
                        hook_tension_score=float(res.get("hook_tension_score", 6.5)),
                        info_density_score=float(res.get("info_density_score", 6.5)),
                        value_delta_score=float(res.get("value_delta_score", 6.5)),
                        technical_precision_score=float(
                            res.get("technical_precision_score", 6.5)
                        ),
                        applied_weights=applied_w,
                        approval_threshold=self.approval_threshold,
                        sentiment_summary=str(
                            res.get("sentiment_summary", "LLM-scored viral candidate")
                        ),
                    )
                    return critique, False
            except Exception:
                # Cleanly degrade to deterministic offline fallback on any error
                pass

        critique = self._heuristic_score(window, applied_w)
        return critique, True

    def _heuristic_score(
        self,
        window: CandidateWindowContract,
        weights: EvaluationWeightsContract,
    ) -> StrategistCritiqueContract:
        """Deterministic offline scoring based on linguistic and pacing heuristics."""
        text_lower = window.transcript_text.lower()
        words = text_lower.split()

        # 1. Hook tension (base 5.5)
        hook_score = 5.5
        if "?" in window.transcript_text:
            hook_score += 1.0
        # Check first 12 words for curiosity hooks
        first_phrase = " ".join(words[:12])
        if any(
            h in first_phrase
            for h in ("you", "why", "how", "what if", "stop", "if you")
        ):
            hook_score += 1.0
        hook_matches = sum(1 for kw in HOOK_KEYWORDS if kw in text_lower)
        hook_score += min(hook_matches * 0.4, 2.5)
        hook_score = max(4.0, min(9.8, hook_score))

        # 2. Information density (base 5.5)
        info_score = 5.5
        wps = window.words_per_second
        if 2.0 <= wps <= 3.2:
            info_score += 1.8
        elif 1.6 <= wps <= 3.8:
            info_score += 0.8
        tech_matches = sum(1 for kw in TECHNICAL_TERMS if kw in text_lower)
        info_score += min(tech_matches * 0.4, 2.5)
        info_score = max(4.0, min(9.8, info_score))

        # 3. Value delta (base 5.0)
        delta_score = 5.0
        delta_matches = sum(1 for kw in DELTA_TERMS if kw in text_lower)
        delta_score += min(delta_matches * 0.6, 3.5)
        delta_score = max(4.0, min(9.8, delta_score))

        # 4. Technical precision (base 5.5)
        tech_score = 5.5
        # Numbers, percentages, or metrics
        digits_count = sum(1 for w in words if any(char.isdigit() for char in w))
        tech_score += min(digits_count * 0.5, 2.5)
        tech_score += min(tech_matches * 0.3, 2.0)
        tech_score = max(4.0, min(9.8, tech_score))

        return StrategistCritiqueContract.from_scores(
            hook_tension_score=round(hook_score, 2),
            info_density_score=round(info_score, 2),
            value_delta_score=round(delta_score, 2),
            technical_precision_score=round(tech_score, 2),
            applied_weights=weights,
            approval_threshold=self.approval_threshold,
            sentiment_summary="Deterministic offline heuristic evaluation.",
        )

    def rank_windows(
        self,
        windows: Sequence[CandidateWindowContract],
        top_k: int = 5,
        max_candidates: int = 12,
        weights: EvaluationWeightsContract | None = None,
        llm_runner: Callable[[str], dict[str, Any]] | None = None,
    ) -> list[tuple[CandidateWindowContract, StrategistCritiqueContract, bool]]:
        """Shortlist, score, and rank candidate windows by publish_confidence descending."""
        shortlisted = shortlist_candidate_windows(
            windows, max_candidates=max_candidates
        )
        scored: list[
            tuple[CandidateWindowContract, StrategistCritiqueContract, bool]
        ] = []

        for win in shortlisted:
            critique, used_fallback = self.score_window(
                win, weights=weights, llm_runner=llm_runner
            )
            scored.append((win, critique, used_fallback))

        # Sort primarily by publish_confidence descending, secondarily by weighted_score
        scored.sort(
            key=lambda item: (item[1].publish_confidence, item[1].weighted_score),
            reverse=True,
        )
        return scored[:top_k]
