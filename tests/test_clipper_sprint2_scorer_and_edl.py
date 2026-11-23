"""Unit tests for Sprint 2 (Moment Scorer & Verified EDL Builder).

100% offline, zero network dependencies, executing with high signal and fast performance.
"""

from typing import Any

import pytest

from content_creation.clipper import (
    ClipScoringPipeline,
    MomentScorer,
    build_candidate_windows,
    build_verified_clip_edl,
    shortlist_candidate_windows,
    verify_and_snap_cuts,
)
from content_creation.contracts.agency import (
    EvaluationWeightsContract,
    StrategistCritiqueContract,
)
from content_creation.contracts.clipper import (
    CandidateWindowContract,
    ClipCutRangeContract,
    ClipEDLContract,
    TranscriptSegmentContract,
    VideoSourceContract,
)


def _build_synthetic_2hour_video_source() -> VideoSourceContract:
    """Helper creating a 2-hour video source with 2,400 segments (3s each)."""
    segments: list[TranscriptSegmentContract] = []
    for i in range(2400):
        start = i * 3.0
        end = start + 3.0
        # Inject varied content to create natural signal gradients
        if i % 100 == 0:
            text = f"Why does this neural transformer model break benchmark accuracy? Here is the secret reason {i}."
        elif i % 25 == 0:
            text = f"Instead of standard backprop, we compute gradient updates 5 times faster with this method."
        else:
            text = f"Segment {i} continuous explanation of algorithmic data structures and compute efficiency."

        segments.append(
            TranscriptSegmentContract(
                segment_index=i,
                start_second=start,
                end_second=end,
                text=text,
            )
        )

    return VideoSourceContract(
        job_id="job_2hr_synth",
        source_url="https://www.youtube.com/watch?v=0123456789A",
        local_video_path="/mock/2hr_synth.mp4",
        title="Deep Dive: Neural Transformer Architectures",
        duration_seconds=7200.0,
        width=1920,
        height=1080,
        transcript_source="youtube_manual",
        segments=tuple(segments),
    )


# =====================================================================
# 1. Overlap Suppression Pre-Filter Tests
# =====================================================================


class TestOverlapSuppressionPreFilter:
    """Verify greedy overlap suppression reduces dense candidate windows to non-overlapping set."""

    def test_overlap_suppression_reduces_80plus_to_max_12(self) -> None:
        source = _build_synthetic_2hour_video_source()
        # 2,400 segments at 90s/20s overlap produces ~100 candidate windows
        raw_windows = build_candidate_windows(
            source.segments,
            window_seconds=90.0,
            overlap_seconds=20.0,
            min_words=40,
        )
        assert len(raw_windows) >= 80

        shortlisted = shortlist_candidate_windows(raw_windows, max_candidates=12)
        assert len(shortlisted) <= 12
        assert len(shortlisted) > 0

        # Verify no significant overlaps in the shortlisted set
        for i in range(len(shortlisted) - 1):
            curr = shortlisted[i]
            nxt = shortlisted[i + 1]
            overlap_sec = max(
                0.0,
                min(curr.end_second, nxt.end_second)
                - max(curr.start_second, nxt.start_second),
            )
            shorter_dur = min(
                curr.end_second - curr.start_second, nxt.end_second - nxt.start_second
            )
            assert overlap_sec <= 15.0 or (overlap_sec / shorter_dur) <= 0.25


# =====================================================================
# 2. Weights & Sigmoid Ranking Tests
# =====================================================================


class TestWeightsAndSigmoidRanking:
    """Verify weight variations shift weighted_score, publish_confidence, and ranking."""

    def test_weights_shift_score_and_confidence(self) -> None:
        # Window with high hook tension (questions/contrast) but lower technical terminology
        win_hook = CandidateWindowContract(
            window_id="win_hook",
            start_second=0.0,
            end_second=60.0,
            transcript_text="Why is everyone wrong about this? What if everything you believed is a lie?",
            segment_indices=(0, 1),
            word_count=50,
            words_per_second=2.5,
        )

        scorer = MomentScorer()

        # Weight profile 1: Heavily prioritizes hook tension
        hook_weights = EvaluationWeightsContract(
            hook_tension=0.70,
            info_density=0.10,
            value_delta=0.10,
            technical_precision=0.10,
        )
        critique_hook, _ = scorer.score_window(win_hook, weights=hook_weights)

        # Weight profile 2: Heavily prioritizes technical precision
        tech_weights = EvaluationWeightsContract(
            hook_tension=0.10,
            info_density=0.10,
            value_delta=0.10,
            technical_precision=0.70,
        )
        critique_tech, _ = scorer.score_window(win_hook, weights=tech_weights)

        # Under hook-heavy weights, the score and confidence should be higher than under tech-heavy weights
        assert critique_hook.weighted_score > critique_tech.weighted_score
        assert critique_hook.publish_confidence >= critique_tech.publish_confidence
        assert 0.0 <= critique_hook.publish_confidence <= 1.0
        assert 0.0 <= critique_tech.publish_confidence <= 1.0


# =====================================================================
# 3. Live Mock & Offline Fallback Tests
# =====================================================================


class TestLiveMockAndOfflineFallback:
    """Verify LLM runner scoring and graceful degradation to deterministic fallback."""

    def test_live_mock_runner_scores(self) -> None:
        win = CandidateWindowContract(
            window_id="win_test",
            start_second=10.0,
            end_second=45.0,
            transcript_text="Custom LLM evaluated text on deep learning transformers.",
            segment_indices=(2, 3),
            word_count=45,
            words_per_second=2.2,
        )

        def mock_llm(prompt: str) -> dict[str, Any]:
            assert "win_test" in prompt
            return {
                "hook_tension_score": 9.2,
                "info_density_score": 8.8,
                "value_delta_score": 8.5,
                "technical_precision_score": 9.0,
                "sentiment_summary": "Incredible retention hook with strong viral velocity.",
            }

        scorer = MomentScorer()
        critique, used_fallback = scorer.score_window(win, llm_runner=mock_llm)

        assert used_fallback is False
        assert critique.hook_tension_score == 9.2
        assert critique.weighted_score >= 8.5
        assert critique.publish_confidence > 0.8
        assert "Incredible retention hook" in critique.sentiment_summary

    def test_raising_exception_in_llm_runner_falls_back_cleanly(self) -> None:
        win = CandidateWindowContract(
            window_id="win_err",
            start_second=0.0,
            end_second=30.0,
            transcript_text="Text when LLM service is offline or throws rate limit.",
            segment_indices=(0,),
            word_count=42,
            words_per_second=2.0,
        )

        def failing_llm(prompt: str) -> dict[str, Any]:
            raise ConnectionError("LLM API endpoint timeout (mocked)")

        scorer = MomentScorer()
        critique, used_fallback = scorer.score_window(win, llm_runner=failing_llm)

        # Must not crash, returns valid critique with used_fallback = True
        assert used_fallback is True
        assert isinstance(critique, StrategistCritiqueContract)
        assert critique.weighted_score > 0.0
        assert 0.0 <= critique.publish_confidence <= 1.0


# =====================================================================
# 4. Timestamp Snapping & Anti-Jitter Guardrail Tests
# =====================================================================


class TestTimestampSnappingAndAntiJitter:
    """Verify strict segment boundary snapping, spoken text grounding, and anti-jitter merging."""

    def test_snapping_out_of_bounds_and_mid_segment_timestamps(self) -> None:
        segments = (
            TranscriptSegmentContract(
                segment_index=0,
                start_second=0.0,
                end_second=5.0,
                text="Welcome everyone.",
            ),
            TranscriptSegmentContract(
                segment_index=1,
                start_second=5.0,
                end_second=10.0,
                text="Today we explore attention.",
            ),
            TranscriptSegmentContract(
                segment_index=2,
                start_second=10.0,
                end_second=15.0,
                text="Transformers are powerful.",
            ),
            TranscriptSegmentContract(
                segment_index=3, start_second=15.0, end_second=16.0, text="Yep."
            ),  # 1s micro-cut candidate
            TranscriptSegmentContract(
                segment_index=4,
                start_second=16.5,
                end_second=25.0,
                text="Here is the architecture demo.",
            ),
        )
        source = VideoSourceContract(
            job_id="j_snap",
            local_video_path="/mock/snap.mp4",
            title="Snapping Demo",
            duration_seconds=25.0,
            transcript_source="youtube_manual",
            segments=segments,
        )

        # Raw cuts with mid-segment timestamps, hallucinated paraphrase text, and micro-cuts
        raw_cuts = [
            # Mid-segment cut [2.3s, 7.8s] overlapping segments 0 and 1
            {
                "start_second": 2.3,
                "end_second": 7.8,
                "spoken_text": "Hallucinated paraphrase of attention",
                "overlay_text": "Watch This",
            },
            # Gap of 0.6s from 7.8s -> [8.4s, 14.2s] overlapping segments 1 and 2
            {
                "start_second": 8.4,
                "end_second": 14.2,
                "spoken_text": "Hallucinated second part",
                "overlay_text": "Crazy Insight",
            },
            # Choppy 0.8s micro-cut [15.0s, 15.8s]
            {
                "start_second": 15.0,
                "end_second": 15.8,
                "spoken_text": "Yep",
                "overlay_text": "Short",
            },
        ]

        verified_cuts, total_duration = verify_and_snap_cuts(
            raw_cuts=raw_cuts,
            source=source,
            target_min_seconds=10.0,
            target_max_seconds=30.0,
        )

        assert len(verified_cuts) >= 1
        # Cuts must be strictly non-overlapping and sorted
        for i in range(len(verified_cuts) - 1):
            assert verified_cuts[i].end_second <= verified_cuts[i + 1].start_second

        # Every cut start_second and end_second must match real TranscriptSegmentContract boundaries
        valid_starts = {s.start_second for s in segments}
        valid_ends = {s.end_second for s in segments}
        for c in verified_cuts:
            assert c.start_second in valid_starts
            assert c.end_second in valid_ends
            # Spoken text must NOT contain the hallucinated text; must be grounded from source
            assert "Hallucinated" not in c.spoken_text
            assert any(seg.text in c.spoken_text for seg in segments)

        # Total duration must equal sum of cut durations within 0.01s
        sum_durations = sum(c.end_second - c.start_second for c in verified_cuts)
        assert abs(total_duration - sum_durations) < 0.01


# =====================================================================
# 5. End-to-End Clip Scoring Pipeline Tests
# =====================================================================


class TestEndToEndPipeline:
    """Verify ClipScoringPipeline produces valid, sorted ClipEDLContract objects."""

    def test_pipeline_generate_ranked_clips(self) -> None:
        source = _build_synthetic_2hour_video_source()
        pipeline = ClipScoringPipeline()

        results = pipeline.generate_ranked_clips(
            source=source,
            top_k=5,
            max_candidates=12,
            layout_preset="split_30_70_gaming",
            facecam_corner="top_left",
        )

        assert len(results) == 5
        # Verify ranking order: publish_confidence descending
        for i in range(len(results) - 1):
            curr_conf = results[i].critique.publish_confidence
            next_conf = results[i + 1].critique.publish_confidence
            assert curr_conf >= next_conf

        # Verify each result contains a valid ClipEDLContract ready for FFmpeg
        for res in results:
            edl = res.edl
            assert isinstance(edl, ClipEDLContract)
            assert edl.job_id == source.job_id
            assert edl.layout_preset == "split_30_70_gaming"
            assert edl.facecam_corner == "top_left"
            assert len(edl.cuts) >= 1
            assert edl.total_duration_seconds > 0.0
            # ClipEDL internal duration validation
            sum_cuts = sum(c.end_second - c.start_second for c in edl.cuts)
            assert abs(edl.total_duration_seconds - sum_cuts) <= 0.25
            assert edl.publish_confidence == res.critique.publish_confidence
            assert res.used_fallback is True
