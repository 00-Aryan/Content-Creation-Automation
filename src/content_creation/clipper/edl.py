"""Extractive Transcript Trimmer & Verified EDL Builder (Lane 0 / EDL).

Generates grounded, non-overlapping Edit Decision Lists (ClipEDLContract)
with strict segment boundary snapping and anti-jitter stability guardrails.
"""

import uuid
from typing import Any, Callable, Sequence

from content_creation.contracts.agency import StrategistCritiqueContract
from content_creation.contracts.clipper import (
    ClipCutRangeContract,
    ClipEDLContract,
    ClipLayoutPreset,
    FacecamCorner,
    TranscriptSegmentContract,
    VideoSourceContract,
)


def _ground_cut_from_segments(
    start_sec: float,
    end_sec: float,
    source_segments: Sequence[TranscriptSegmentContract],
    source_duration: float,
    overlay_text: str = "",
) -> ClipCutRangeContract | None:
    """Snap timestamps to enclosing/overlapping source segments and ground spoken text."""
    if not source_segments:
        return None

    # Clamp bounds to valid source duration
    clamped_start = max(0.0, min(start_sec, source_duration))
    clamped_end = max(clamped_start, min(end_sec, source_duration))

    # Find overlapping segments
    overlapping = [
        s
        for s in source_segments
        if max(s.start_second, clamped_start) < min(s.end_second, clamped_end)
    ]

    if not overlapping:
        # Snap to closest segment if cut fell into a silent gap
        closest = min(
            source_segments, key=lambda s: abs(s.start_second - clamped_start)
        )
        overlapping = [closest]

    snapped_start = min(s.start_second for s in overlapping)
    snapped_end = max(s.end_second for s in overlapping)

    # Ensure end > start
    if snapped_end <= snapped_start:
        snapped_end = snapped_start + 1.0

    grounded_text = " ".join(s.text.strip() for s in overlapping if s.text.strip())
    if not grounded_text:
        grounded_text = overlapping[0].text.strip() or "Clip excerpt"

    clean_overlay = overlay_text.strip()
    if len(clean_overlay) > 45:
        clean_overlay = clean_overlay[:42] + "..."

    return ClipCutRangeContract(
        start_second=round(snapped_start, 3),
        end_second=round(snapped_end, 3),
        spoken_text=grounded_text,
        overlay_text=clean_overlay,
    )


def verify_and_snap_cuts(
    raw_cuts: Sequence[ClipCutRangeContract | dict[str, Any]],
    source: VideoSourceContract,
    target_min_seconds: float = 20.0,
    target_max_seconds: float = 58.0,
) -> tuple[tuple[ClipCutRangeContract, ...], float]:
    """Snap raw cuts to real transcript segment boundaries and apply stability guardrails.

    Guardrails applied:
    1. Snap start/end timestamps strictly to source TranscriptSegmentContract boundaries.
    2. Ground spoken_text directly from source segments (eliminates hallucinated text).
    3. Merge adjacent cuts separated by < 1.0s gap (anti-jitter).
    4. Drop or merge isolated micro-cuts shorter than 1.5s.
    5. Ensure strictly non-overlapping cuts sorted in ascending start_second order.
    6. Clamp/trim total duration within target bounds [target_min_seconds, target_max_seconds].
    """
    if not raw_cuts:
        # Fallback: create a single cut spanning the first 20-58 seconds of segments
        if source.segments:
            first_seg = source.segments[0]
            curr_dur = 0.0
            sel_segments: list[TranscriptSegmentContract] = []
            for s in source.segments:
                sel_segments.append(s)
                curr_dur = s.end_second - first_seg.start_second
                if curr_dur >= target_min_seconds:
                    if curr_dur > target_max_seconds and len(sel_segments) > 1:
                        sel_segments.pop()
                    break

            last_seg = sel_segments[-1]
            grounded = " ".join(s.text.strip() for s in sel_segments if s.text.strip())
            single_cut = ClipCutRangeContract(
                start_second=first_seg.start_second,
                end_second=last_seg.end_second,
                spoken_text=grounded,
                overlay_text="Key Takeaway",
            )
            dur = round(single_cut.end_second - single_cut.start_second, 3)
            return (single_cut,), dur
        else:
            fallback_cut = ClipCutRangeContract(
                start_second=0.0,
                end_second=min(source.duration_seconds, 30.0),
                spoken_text="Video excerpt",
                overlay_text="Watch Now",
            )
            return (fallback_cut,), round(
                fallback_cut.end_second - fallback_cut.start_second, 3
            )

    # 1. Snap each raw cut to source segments
    snapped_cuts: list[ClipCutRangeContract] = []
    for rc in raw_cuts:
        if isinstance(rc, dict):
            s_sec = float(rc.get("start_second", 0.0))
            e_sec = float(rc.get("end_second", s_sec + 5.0))
            overlay = str(rc.get("overlay_text", ""))
        else:
            s_sec = rc.start_second
            e_sec = rc.end_second
            overlay = rc.overlay_text

        cut = _ground_cut_from_segments(
            start_sec=s_sec,
            end_sec=e_sec,
            source_segments=source.segments,
            source_duration=source.duration_seconds,
            overlay_text=overlay,
        )
        if cut:
            snapped_cuts.append(cut)

    if not snapped_cuts:
        return verify_and_snap_cuts([], source, target_min_seconds, target_max_seconds)

    # 2. Sort cuts ascending by start_second
    snapped_cuts.sort(key=lambda c: c.start_second)

    # 3. Merge adjacent cuts separated by < 1.0s or overlapping
    merged: list[ClipCutRangeContract] = [snapped_cuts[0]]
    for next_cut in snapped_cuts[1:]:
        curr = merged[-1]
        # Overlapping or gap < 1.0s
        if next_cut.start_second - curr.end_second < 1.0:
            new_start = curr.start_second
            new_end = max(curr.end_second, next_cut.end_second)
            # Re-ground merged span from source segments
            merged_cut = _ground_cut_from_segments(
                start_sec=new_start,
                end_sec=new_end,
                source_segments=source.segments,
                source_duration=source.duration_seconds,
                overlay_text=curr.overlay_text or next_cut.overlay_text,
            )
            if merged_cut:
                merged[-1] = merged_cut
        else:
            merged.append(next_cut)

    # 4. Filter micro-cuts (< 1.5s)
    clean_cuts: list[ClipCutRangeContract] = []
    for cut in merged:
        dur = cut.end_second - cut.start_second
        if dur >= 1.5:
            clean_cuts.append(cut)
        else:
            # If we have existing cuts and gap is small, merge into previous
            if clean_cuts and (cut.start_second - clean_cuts[-1].end_second < 2.0):
                prev = clean_cuts[-1]
                new_cut = _ground_cut_from_segments(
                    start_sec=prev.start_second,
                    end_sec=cut.end_second,
                    source_segments=source.segments,
                    source_duration=source.duration_seconds,
                    overlay_text=prev.overlay_text or cut.overlay_text,
                )
                if new_cut:
                    clean_cuts[-1] = new_cut
            # If isolated and we already have valid cuts, drop the micro-cut
            elif not clean_cuts:
                # If it's the very first cut, expand it to at least 1.5s
                expanded_cut = _ground_cut_from_segments(
                    start_sec=cut.start_second,
                    end_sec=cut.start_second + 2.0,
                    source_segments=source.segments,
                    source_duration=source.duration_seconds,
                    overlay_text=cut.overlay_text,
                )
                if expanded_cut:
                    clean_cuts.append(expanded_cut)

    if not clean_cuts:
        return verify_and_snap_cuts([], source, target_min_seconds, target_max_seconds)

    # 5. Enforce target duration clamp (up to target_max_seconds)
    budget_cuts: list[ClipCutRangeContract] = []
    accumulated_dur = 0.0

    for cut in clean_cuts:
        cut_dur = cut.end_second - cut.start_second
        if accumulated_dur + cut_dur <= target_max_seconds:
            budget_cuts.append(cut)
            accumulated_dur += cut_dur
        else:
            remaining = target_max_seconds - accumulated_dur
            if remaining >= 1.5 and budget_cuts:
                # Add partially trimmed cut
                trimmed_end = cut.start_second + remaining
                trimmed = _ground_cut_from_segments(
                    start_sec=cut.start_second,
                    end_sec=trimmed_end,
                    source_segments=source.segments,
                    source_duration=source.duration_seconds,
                    overlay_text=cut.overlay_text,
                )
                if trimmed and (trimmed.end_second - trimmed.start_second >= 1.5):
                    # Ensure no overlap with previous cut
                    if trimmed.start_second >= budget_cuts[-1].end_second:
                        budget_cuts.append(trimmed)
            break

    if not budget_cuts:
        budget_cuts = [clean_cuts[0]]

    # Ensure strictly sorted and non-overlapping
    final_cuts: list[ClipCutRangeContract] = [budget_cuts[0]]
    for next_c in budget_cuts[1:]:
        prev_c = final_cuts[-1]
        if next_c.start_second > prev_c.end_second:
            final_cuts.append(next_c)
        elif next_c.end_second > prev_c.end_second:
            # Overlapping: extend previous cut
            extended = _ground_cut_from_segments(
                start_sec=prev_c.start_second,
                end_sec=next_c.end_second,
                source_segments=source.segments,
                source_duration=source.duration_seconds,
                overlay_text=prev_c.overlay_text or next_c.overlay_text,
            )
            if extended:
                final_cuts[-1] = extended

    total_duration = round(sum(c.end_second - c.start_second for c in final_cuts), 3)
    return tuple(final_cuts), total_duration


def build_verified_clip_edl(
    candidate: Any,
    source: VideoSourceContract,
    critique: StrategistCritiqueContract,
    layout_preset: ClipLayoutPreset = "center_9_16",
    facecam_corner: FacecamCorner = "top_right",
    llm_runner: Callable[[str], dict[str, Any]] | None = None,
    target_min_seconds: float = 20.0,
    target_max_seconds: float = 58.0,
) -> ClipEDLContract:
    """Build a validated, non-overlapping ClipEDLContract for short-form video rendering."""
    title = f"{source.title}: Key Insight"
    overlay_text = "Must-Watch Insight"
    hook_reason = critique.sentiment_summary or "High retention hook arc"
    raw_cuts: list[dict[str, Any]] = []

    if llm_runner is not None:
        try:
            prompt = (
                f"Director: Select the best contiguous cut range (20s-58s) from window {candidate.window_id}:\n"
                f"Text: {candidate.transcript_text}\n"
                f"Window bounds: {candidate.start_second:.1f}s - {candidate.end_second:.1f}s"
            )
            res = llm_runner(prompt)
            if isinstance(res, dict):
                title = str(res.get("title", title))
                overlay_text = str(res.get("overlay_text", overlay_text))
                hook_reason = str(res.get("hook_reason", hook_reason))
                if "cuts" in res and isinstance(res["cuts"], (list, tuple)):
                    raw_cuts = list(res["cuts"])
        except Exception:
            pass

    if not raw_cuts:
        # Default extractive trim: use candidate window's span
        raw_cuts = [
            {
                "start_second": candidate.start_second,
                "end_second": min(
                    candidate.end_second, candidate.start_second + target_max_seconds
                ),
                "spoken_text": candidate.transcript_text,
                "overlay_text": overlay_text,
            }
        ]

    verified_cuts, total_duration = verify_and_snap_cuts(
        raw_cuts=raw_cuts,
        source=source,
        target_min_seconds=target_min_seconds,
        target_max_seconds=target_max_seconds,
    )

    clip_id = f"clip_{candidate.window_id}_{uuid.uuid4().hex[:6]}"

    return ClipEDLContract(
        clip_id=clip_id,
        job_id=source.job_id,
        title=title,
        layout_preset=layout_preset,
        facecam_corner=facecam_corner,
        cuts=verified_cuts,
        total_duration_seconds=total_duration,
        publish_confidence=critique.publish_confidence,
        hook_reason=hook_reason,
    )
