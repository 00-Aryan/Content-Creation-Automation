"""Unified Clipper Scoring & EDL Pipeline (Lane 0 / Pipeline).

Wires candidate transcript chunking, moment scoring, and verified EDL generation
into an end-to-end service for automated short-form video extraction.
"""

from dataclasses import dataclass
from typing import Any, Callable

from content_creation.clipper.chunker import build_candidate_windows
from content_creation.clipper.edl import build_verified_clip_edl
from content_creation.clipper.scorer import MomentScorer
from content_creation.contracts.agency import (
    EvaluationWeightsContract,
    StrategistCritiqueContract,
)
from content_creation.contracts.clipper import (
    CandidateWindowContract,
    ClipEDLContract,
    ClipLayoutPreset,
    FacecamCorner,
    VideoSourceContract,
)


@dataclass(frozen=True)
class ScoredClipResult:
    """Packaged scoring and EDL outcome for a single ranked clip."""

    edl: ClipEDLContract
    critique: StrategistCritiqueContract
    window: CandidateWindowContract
    used_fallback: bool


class ClipScoringPipeline:
    """Unified pipeline extracting and ranking short-form video clips from full video sources."""

    def __init__(
        self,
        scorer: MomentScorer | None = None,
    ) -> None:
        self.scorer = scorer or MomentScorer()

    def generate_ranked_clips(
        self,
        source: VideoSourceContract,
        *,
        top_k: int = 5,
        max_candidates: int = 12,
        weights: EvaluationWeightsContract | None = None,
        layout_preset: ClipLayoutPreset = "center_9_16",
        facecam_corner: FacecamCorner = "top_right",
        llm_runner: Callable[[str], dict[str, Any]] | None = None,
    ) -> list[ScoredClipResult]:
        """Generate, rank, and build verified EDLs for top viral moments in the source video.

        Steps:
        1. Build sliding candidate windows snapped to segment boundaries.
        2. Shortlist non-overlapping windows and score via MomentScorer.
        3. Build verified, grounded ClipEDLContract instances for top_k moments.
        """
        # 1. Build sliding candidate windows
        windows = build_candidate_windows(
            source.segments,
            window_seconds=90.0,
            overlap_seconds=20.0,
            min_words=40,
        )
        if not windows:
            return []

        # 2. Score and rank windows
        ranked = self.scorer.rank_windows(
            windows=windows,
            top_k=top_k,
            max_candidates=max_candidates,
            weights=weights,
            llm_runner=llm_runner,
        )

        # 3. Build verified EDL for each top candidate
        results: list[ScoredClipResult] = []
        for win, critique, used_fallback in ranked:
            edl = build_verified_clip_edl(
                candidate=win,
                source=source,
                critique=critique,
                layout_preset=layout_preset,
                facecam_corner=facecam_corner,
                llm_runner=llm_runner,
            )
            results.append(
                ScoredClipResult(
                    edl=edl,
                    critique=critique,
                    window=win,
                    used_fallback=used_fallback,
                )
            )

        return results
