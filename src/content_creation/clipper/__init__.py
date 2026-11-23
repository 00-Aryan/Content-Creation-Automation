"""Clipper module for Content Creation Automation.

Provides media intake, transcript chunking, moment scoring, and verified EDL generation.
"""

from content_creation.clipper.chunker import build_candidate_windows
from content_creation.clipper.edl import build_verified_clip_edl, verify_and_snap_cuts
from content_creation.clipper.intake import (
    IntakeError,
    MediaIntakeService,
    extract_youtube_video_id,
    parse_json3_segments,
    parse_vtt_segments,
)
from content_creation.clipper.pipeline import ClipScoringPipeline, ScoredClipResult
from content_creation.clipper.scorer import MomentScorer, shortlist_candidate_windows

__all__ = [
    "build_candidate_windows",
    "build_verified_clip_edl",
    "ClipScoringPipeline",
    "extract_youtube_video_id",
    "IntakeError",
    "MediaIntakeService",
    "MomentScorer",
    "parse_json3_segments",
    "parse_vtt_segments",
    "ScoredClipResult",
    "shortlist_candidate_windows",
    "verify_and_snap_cuts",
]
