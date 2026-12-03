"""Memory-Safe Sliding-Window Transcript Chunker (Lane 0 / Synthesis).

Provides linear-time streaming window chunking across long transcripts,
snapping window bounds to segment boundaries and filtering dead-air windows.
"""

from typing import Sequence

from content_creation.contracts.clipper import (
    CandidateWindowContract,
    TranscriptSegmentContract,
)


def build_candidate_windows(
    segments: Sequence[TranscriptSegmentContract],
    window_seconds: float = 90.0,
    overlap_seconds: float = 20.0,
    min_words: int = 40,
) -> list[CandidateWindowContract]:
    """Build candidate windows over transcript segments with linear-time memory efficiency.

    Args:
        segments: Sequence of chronological transcript segments.
        window_seconds: Nominal target duration of each candidate window.
        overlap_seconds: Nominal duration of overlap between adjacent windows.
        min_words: Minimum word threshold to discard dead/silent windows.

    Returns:
        List of CandidateWindowContract items snapped to segment boundaries.
    """
    if not segments:
        return []

    # Calculate total words across all segments
    total_words_count = sum(len(s.text.split()) for s in segments)

    if total_words_count < min_words:
        # Fallback window spanning entire video when video itself has fewer than min_words
        first_seg = segments[0]
        last_seg = segments[-1]
        transcript_text = " ".join(s.text.strip() for s in segments if s.text.strip())
        duration = max(last_seg.end_second - first_seg.start_second, 0.001)
        wps = round(total_words_count / duration, 2)
        return [
            CandidateWindowContract(
                window_id="win_fallback_0000",
                start_second=first_seg.start_second,
                end_second=last_seg.end_second,
                transcript_text=transcript_text,
                segment_indices=tuple(s.segment_index for s in segments),
                word_count=total_words_count,
                words_per_second=wps,
            )
        ]

    n = len(segments)
    step_seconds = max(window_seconds - overlap_seconds, 1.0)
    windows: list[CandidateWindowContract] = []
    start_idx = 0
    window_counter = 0

    while start_idx < n:
        start_sec = segments[start_idx].start_second
        target_end_sec = start_sec + window_seconds

        # Snap window boundary to actual segment boundaries
        # Include all segments whose start_second is within nominal target duration
        end_idx = start_idx + 1
        while end_idx < n and segments[end_idx].start_second < target_end_sec:
            end_idx += 1

        window_segments = segments[start_idx:end_idx]
        actual_start_sec = window_segments[0].start_second
        actual_end_sec = window_segments[-1].end_second

        text = " ".join(s.text.strip() for s in window_segments if s.text.strip())
        words = text.split()
        word_count = len(words)
        duration = max(actual_end_sec - actual_start_sec, 0.001)
        wps = round(word_count / duration, 2)

        if word_count >= min_words:
            windows.append(
                CandidateWindowContract(
                    window_id=f"win_{window_counter:04d}",
                    start_second=actual_start_sec,
                    end_second=actual_end_sec,
                    transcript_text=text,
                    segment_indices=tuple(s.segment_index for s in window_segments),
                    word_count=word_count,
                    words_per_second=wps,
                )
            )
            window_counter += 1

        # Advance window start by window_seconds - overlap_seconds
        next_target_start = start_sec + step_seconds
        next_start_idx = start_idx + 1
        while (
            next_start_idx < n
            and segments[next_start_idx].start_second < next_target_start
        ):
            next_start_idx += 1

        # Ensure forward progress even if a single segment is unusually long
        if next_start_idx <= start_idx:
            next_start_idx = start_idx + 1

        start_idx = next_start_idx

    return windows
