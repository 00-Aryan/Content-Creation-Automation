"""Seam Stitcher & Global Baseline Normalizer for Video RAG Foundation.

Stitches overlapping batch outputs across 5-minute boundaries, applying:
- 15-second seam deduplication across adjacent batches.
- Transcript segment deduplication and monotonic re-indexing (0..M-1).
- Silence interval coalescing and chronological RMS/scene cut signal merging.
- Full-VOD global baseline statistics computation (RMS mean/std, WPS mean/std, mean ZCR variance).
"""

from dataclasses import dataclass
import re
from typing import Sequence

import numpy as np

from content_creation.contracts.clipper import TranscriptSegmentContract
from content_creation.contracts.video_rag import BatchOutputContract


@dataclass(frozen=True)
class StitchedVodData:
    """Full-VOD stitched signals, deduplicated transcript, and global baselines."""

    video_id: str
    total_duration_seconds: float
    segments: tuple[TranscriptSegmentContract, ...]
    rms_frames: tuple[tuple[float, float], ...]
    silence_intervals: tuple[tuple[float, float], ...]
    scene_cut_timestamps: tuple[float, ...]
    global_rms_mean: float
    global_rms_std: float
    global_wps_mean: float
    global_wps_std: float
    mean_zcr_variance: float
    batch_count: int


def _normalize_text(text: str) -> str:
    """Normalize text by lowercasing and stripping non-alphanumeric punctuation."""
    return re.sub(r"[^\w\s]", "", text.lower()).strip()


def stitch_batch_outputs(
    batch_outputs: Sequence[BatchOutputContract],
    *,
    overlap_seconds: float = 15.0,
) -> StitchedVodData:
    """Stitch sequential overlapping batch outputs into a continuous VOD data structure.

    Args:
        batch_outputs: Chronological sequence of BatchOutputContract instances.
        overlap_seconds: Expected duration of adjacent batch overlap in seconds (default: 15.0).

    Returns:
        StitchedVodData containing merged, deduplicated, and globally normalized signals.
    """
    if not batch_outputs:
        return StitchedVodData(
            video_id="",
            total_duration_seconds=0.0,
            segments=(),
            rms_frames=(),
            silence_intervals=(),
            scene_cut_timestamps=(),
            global_rms_mean=-90.0,
            global_rms_std=0.0,
            global_wps_mean=0.0,
            global_wps_std=0.0,
            mean_zcr_variance=0.0,
            batch_count=0,
        )

    # 1. Sort batches ascending by batch_index
    sorted_batches = sorted(batch_outputs, key=lambda b: b.checkpoint.batch_index)
    n_batches = len(sorted_batches)
    video_id = sorted_batches[0].checkpoint.video_id
    total_duration_seconds = max(b.checkpoint.end_second for b in sorted_batches)
    half_overlap = overlap_seconds / 2.0

    # 2. Owned timestamp boundary checker per batch
    def is_owned(ts: float, batch_idx: int) -> bool:
        if n_batches == 1:
            return True
        if batch_idx == 0:
            # Batch 0: timestamp < batch_end - half_overlap
            upper_bound = sorted_batches[0].checkpoint.end_second - half_overlap
            return ts < upper_bound
        elif batch_idx == n_batches - 1:
            # Last batch: timestamp >= prev_batch_end - half_overlap
            lower_bound = (
                sorted_batches[n_batches - 2].checkpoint.end_second - half_overlap
            )
            return ts >= lower_bound
        else:
            # Middle batches: prev_batch_end - half_overlap <= ts < batch_end - half_overlap
            lower_bound = (
                sorted_batches[batch_idx - 1].checkpoint.end_second - half_overlap
            )
            upper_bound = (
                sorted_batches[batch_idx].checkpoint.end_second - half_overlap
            )
            return lower_bound <= ts < upper_bound

    # 3. Collect seam-filtered items across batches
    raw_segments: list[TranscriptSegmentContract] = []
    raw_rms: list[tuple[float, float]] = []
    raw_silence: list[tuple[float, float]] = []
    raw_scenes: list[float] = []

    for k, batch in enumerate(sorted_batches):
        # Segments (evaluated at segment midpoint)
        for seg in batch.segments:
            mid = (seg.start_second + seg.end_second) / 2.0
            if is_owned(mid, k):
                raw_segments.append(seg)

        # RMS audio frames (evaluated at frame timestamp)
        for pts, val in batch.signals.rms_frames:
            if is_owned(pts, k):
                raw_rms.append((pts, val))

        # Silence intervals (evaluated at interval midpoint)
        for s_start, s_end in batch.signals.silence_intervals:
            mid = (s_start + s_end) / 2.0
            if is_owned(mid, k):
                raw_silence.append((s_start, s_end))

        # Scene cut transitions (evaluated at timestamp)
        for cut_ts in batch.signals.scene_cut_timestamps:
            if is_owned(cut_ts, k):
                raw_scenes.append(cut_ts)

    # 4. Deduplicate and re-index transcript segments
    raw_segments.sort(key=lambda s: (s.start_second, s.end_second))
    deduped_segments: list[TranscriptSegmentContract] = []

    for s in raw_segments:
        if deduped_segments:
            prev = deduped_segments[-1]
            same_text = _normalize_text(s.text) == _normalize_text(prev.text)
            close_time = abs(s.start_second - prev.start_second) <= 1.0
            if same_text and close_time:
                # Skip duplicate segment from overlap window
                continue
        deduped_segments.append(s)

    final_segments = tuple(
        TranscriptSegmentContract(
            segment_index=idx,
            start_second=round(s.start_second, 3),
            end_second=round(s.end_second, 3),
            text=s.text,
        )
        for idx, s in enumerate(deduped_segments)
    )

    # 5. Coalesce overlapping silence spans
    raw_silence.sort(key=lambda span: (span[0], span[1]))
    coalesced_silence: list[tuple[float, float]] = []

    for s_start, s_end in raw_silence:
        if not coalesced_silence:
            coalesced_silence.append((round(s_start, 3), round(s_end, 3)))
        else:
            prev_s, prev_e = coalesced_silence[-1]
            if s_start <= prev_e + 1e-3:
                coalesced_silence[-1] = (prev_s, round(max(prev_e, s_end), 3))
            else:
                coalesced_silence.append((round(s_start, 3), round(s_end, 3)))

    final_silence = tuple(coalesced_silence)

    # 6. Sort and deduplicate RMS frames
    raw_rms.sort(key=lambda frame: frame[0])
    seen_rms_pts: set[float] = set()
    deduped_rms: list[tuple[float, float]] = []

    for pts, val in raw_rms:
        rounded_pts = round(pts, 3)
        if rounded_pts not in seen_rms_pts:
            seen_rms_pts.add(rounded_pts)
            deduped_rms.append((rounded_pts, round(val, 3)))

    final_rms = tuple(deduped_rms)

    # 7. Sort and deduplicate scene cut timestamps
    final_scenes = tuple(sorted(set(round(ts, 3) for ts in raw_scenes)))

    # 8. Compute global baseline statistics
    # RMS statistics
    rms_values = [f[1] for f in final_rms]
    if rms_values:
        global_rms_mean = float(np.mean(rms_values))
        raw_rms_std = float(np.std(rms_values))
        global_rms_std = raw_rms_std if raw_rms_std >= 1e-6 else 0.0
    else:
        global_rms_mean = -90.0
        global_rms_std = 0.0

    # WPS statistics across non-empty segments
    wps_values: list[float] = []
    for seg in final_segments:
        duration = max(0.1, seg.end_second - seg.start_second)
        words = len(seg.text.split())
        if words > 0:
            wps_values.append(words / duration)

    if wps_values:
        global_wps_mean = float(np.mean(wps_values))
        raw_wps_std = float(np.std(wps_values))
        global_wps_std = raw_wps_std if raw_wps_std >= 1e-6 else 0.0
    else:
        global_wps_mean = 0.0
        global_wps_std = 0.0

    # ZCR variance across batches
    zcr_vars = [b.signals.zcr_variance for b in sorted_batches]
    mean_zcr_variance = float(np.mean(zcr_vars)) if zcr_vars else 0.0

    return StitchedVodData(
        video_id=video_id,
        total_duration_seconds=round(total_duration_seconds, 3),
        segments=final_segments,
        rms_frames=final_rms,
        silence_intervals=final_silence,
        scene_cut_timestamps=final_scenes,
        global_rms_mean=round(global_rms_mean, 4),
        global_rms_std=round(global_rms_std, 4),
        global_wps_mean=round(global_wps_mean, 4),
        global_wps_std=round(global_wps_std, 4),
        mean_zcr_variance=round(mean_zcr_variance, 6),
        batch_count=n_batches,
    )
