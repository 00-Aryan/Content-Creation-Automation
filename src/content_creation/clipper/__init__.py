"""Clipper module for Content Creation Automation.

Provides media intake and transcript chunking pipelines.
"""

from content_creation.clipper.chunker import build_candidate_windows
from content_creation.clipper.intake import (
    IntakeError,
    MediaIntakeService,
    extract_youtube_video_id,
    parse_json3_segments,
    parse_vtt_segments,
)

__all__ = [
    "build_candidate_windows",
    "extract_youtube_video_id",
    "IntakeError",
    "MediaIntakeService",
    "parse_json3_segments",
    "parse_vtt_segments",
]
