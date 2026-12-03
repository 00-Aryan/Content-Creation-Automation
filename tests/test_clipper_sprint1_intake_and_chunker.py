"""Unit tests for Sprint 1 (Clipper Foundation): Contracts, yt-dlp intake, and chunker.

100% offline, zero network dependencies, executing with high signal and fast performance.
"""

import json
import subprocess
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from content_creation.clipper.chunker import build_candidate_windows
from content_creation.clipper.intake import (
    IntakeError,
    MediaIntakeService,
    extract_youtube_video_id,
    parse_json3_segments,
    parse_vtt_segments,
    resolve_yt_dlp_executable,
)
from content_creation.contracts.clipper import (
    CandidateWindowContract,
    ClipCutRangeContract,
    ClipEDLContract,
    TranscriptSegmentContract,
    VideoSourceContract,
)

# =====================================================================
# 1. Lane 0 Clipper Contract Validation Tests
# =====================================================================


class TestLane0ClipperContracts:
    """Test validation constraints on Lane 0 clipper contracts."""

    def test_transcript_segment_valid(self) -> None:
        seg = TranscriptSegmentContract(
            segment_index=0,
            start_second=0.0,
            end_second=3.5,
            text="Hello world",
        )
        assert seg.segment_index == 0
        assert seg.start_second == 0.0
        assert seg.end_second == 3.5
        assert seg.text == "Hello world"

    def test_transcript_segment_rejects_end_le_start(self) -> None:
        with pytest.raises(
            ValidationError, match="must be strictly greater than start_second"
        ):
            TranscriptSegmentContract(
                segment_index=0,
                start_second=4.0,
                end_second=4.0,
                text="Zero duration segment",
            )

        with pytest.raises(
            ValidationError, match="must be strictly greater than start_second"
        ):
            TranscriptSegmentContract(
                segment_index=1,
                start_second=5.0,
                end_second=3.0,
                text="Backwards segment",
            )

    def test_transcript_segment_rejects_negative_and_empty(self) -> None:
        with pytest.raises(ValidationError):
            TranscriptSegmentContract(
                segment_index=-1,
                start_second=0.0,
                end_second=1.0,
                text="Invalid index",
            )

        with pytest.raises(ValidationError):
            TranscriptSegmentContract(
                segment_index=0,
                start_second=-0.5,
                end_second=1.0,
                text="Negative start",
            )

        with pytest.raises(ValidationError):
            TranscriptSegmentContract(
                segment_index=0,
                start_second=0.0,
                end_second=1.0,
                text="",
            )

    def test_clip_cut_range_bounds(self) -> None:
        valid_cut = ClipCutRangeContract(
            start_second=1.0,
            end_second=5.5,
            spoken_text="Valid cut excerpt",
            overlay_text="Short hook",
        )
        assert valid_cut.overlay_text == "Short hook"

        with pytest.raises(
            ValidationError, match="must be strictly greater than start_second"
        ):
            ClipCutRangeContract(
                start_second=5.0,
                end_second=5.0,
                spoken_text="Invalid cut",
            )

        # Overlay text max length 45
        with pytest.raises(ValidationError):
            ClipCutRangeContract(
                start_second=0.0,
                end_second=2.0,
                spoken_text="Too long overlay",
                overlay_text="A" * 46,
            )

    def test_clip_edl_rejects_unsorted_cuts(self) -> None:
        cuts = (
            ClipCutRangeContract(
                start_second=10.0, end_second=15.0, spoken_text="Cut 1"
            ),
            ClipCutRangeContract(start_second=5.0, end_second=8.0, spoken_text="Cut 2"),
        )
        with pytest.raises(
            ValidationError, match="must be sorted in ascending start_second order"
        ):
            ClipEDLContract(
                clip_id="c_001",
                job_id="job_001",
                title="Unsorted cuts",
                cuts=cuts,
                total_duration_seconds=8.0,
            )

    def test_clip_edl_rejects_overlapping_cuts(self) -> None:
        cuts = (
            ClipCutRangeContract(start_second=1.0, end_second=6.0, spoken_text="Cut 1"),
            ClipCutRangeContract(start_second=5.5, end_second=9.0, spoken_text="Cut 2"),
        )
        with pytest.raises(ValidationError, match="Cuts must not overlap"):
            ClipEDLContract(
                clip_id="c_002",
                job_id="job_001",
                title="Overlapping cuts",
                cuts=cuts,
                total_duration_seconds=8.5,
            )

    def test_clip_edl_duration_tolerance_validation(self) -> None:
        cuts = (
            ClipCutRangeContract(
                start_second=1.0, end_second=5.0, spoken_text="Cut 1"
            ),  # 4s
            ClipCutRangeContract(
                start_second=6.0, end_second=10.0, spoken_text="Cut 2"
            ),  # 4s
        )
        # Sum = 8.0s. Tolerance is +/- 0.25s
        # 8.2s is within tolerance
        edl_ok = ClipEDLContract(
            clip_id="c_003",
            job_id="job_001",
            title="Tolerance OK",
            cuts=cuts,
            total_duration_seconds=8.2,
        )
        assert edl_ok.total_duration_seconds == 8.2

        # 8.3s exceeds 0.25s tolerance (8.3 - 8.0 = 0.3 > 0.25)
        with pytest.raises(ValidationError, match="within 0.25s tolerance"):
            ClipEDLContract(
                clip_id="c_004",
                job_id="job_001",
                title="Tolerance Exceeded",
                cuts=cuts,
                total_duration_seconds=8.3,
            )

    def test_video_source_extra_forbid_and_duration_gt_zero(self) -> None:
        with pytest.raises(ValidationError):
            VideoSourceContract(
                job_id="j1",
                local_video_path="/tmp/v.mp4",
                title="T",
                duration_seconds=0.0,
                transcript_source="local_whisper",
            )

        with pytest.raises(ValidationError):
            # extra fields forbidden
            VideoSourceContract(  # type: ignore[call-arg]
                job_id="j1",
                local_video_path="/tmp/v.mp4",
                title="T",
                duration_seconds=10.0,
                transcript_source="local_whisper",
                unrecognized_extra="fail",
            )


# =====================================================================
# 2. WebVTT Parser Tests
# =====================================================================


class TestVttParser:
    """Test parsing of WebVTT and YouTube auto-captions."""

    def test_parse_empty_vtt(self) -> None:
        assert parse_vtt_segments("") == ()
        assert parse_vtt_segments("   \n\n  ") == ()

    def test_parse_vtt_with_cue_tags_and_deduplication(self) -> None:
        raw_vtt = """WEBVTT
Kind: captions
Language: en

00:00:00.280 --> 00:00:03.110 align:start position:0%
so<00:00:00.640><c> what</c><00:00:00.800><c> happens</c><00:00:01.040><c> if</c><00:00:01.200><c> we</c>

00:00:03.110 --> 00:00:03.120 align:start position:0%
so what happens if we
 

00:00:03.120 --> 00:00:05.470 align:start position:0%
so what happens if we
take<00:00:03.520><c> the</c><00:00:03.760><c> model</c>
"""
        segments = parse_vtt_segments(raw_vtt)
        assert len(segments) == 2

        assert segments[0].segment_index == 0
        assert segments[0].text == "so what happens if we"
        assert segments[0].start_second == 0.28
        assert segments[0].end_second == 3.12

        assert segments[1].segment_index == 1
        assert segments[1].text == "take the model"
        assert segments[1].start_second == 3.12
        assert segments[1].end_second == 5.47

    def test_parse_vtt_skips_music_and_noise_cues(self) -> None:
        raw_vtt = """WEBVTT

00:00:01.000 --> 00:00:02.500
[Music]

00:00:02.500 --> 00:00:05.000
Real spoken content starts here

00:00:05.000 --> 00:00:06.000
♪
"""
        segments = parse_vtt_segments(raw_vtt)
        assert len(segments) == 1
        assert segments[0].text == "Real spoken content starts here"
        assert segments[0].segment_index == 0

    def test_parse_vtt_strips_zero_width_spaces(self) -> None:
        """YouTube rolling-cue VTTs embed \u200b/\u200c/\u200d/\ufeff around words.

        After stripping, the segment text must contain only printable characters
        and must not start or end with whitespace.
        """
        # Mimic the exact format seen in Ra6sNe8s2Hc.en.vtt:
        # cue text looks like "\u200b\u200b\u200b \u200bWord word word\u200b \u200b\u200b"
        raw_vtt = (
            "WEBVTT\n\n"
            "00:00:00.000 --> 00:00:03.487\n"
            "\u200b\u200b\u200b \u200bWhatever car Nolan steals in GTA VI\u200b \u200b\u200b \u200b\u200b\n\n"
            "00:00:03.567 --> 00:00:04.953\n"
            "\u200b\u200b\u200b \u200bI will buy his father.\u200b \u200b\u200b\n"
        )
        segments = parse_vtt_segments(raw_vtt)
        assert len(segments) == 2
        for seg in segments:
            assert "\u200b" not in seg.text
            assert "\u200c" not in seg.text
            assert "\u200d" not in seg.text
            assert "\ufeff" not in seg.text
            assert seg.text == seg.text.strip()
        assert segments[0].text == "Whatever car Nolan steals in GTA VI"
        assert segments[1].text == "I will buy his father."


# =====================================================================
# 3. JSON3 Subtitle Parser Tests
# =====================================================================


class TestJson3Parser:
    """Test parsing of YouTube JSON3 subtitle events."""

    def test_parse_json3_segments_basic(self) -> None:
        raw_json = json.dumps(
            {
                "events": [
                    {
                        "tStartMs": 500,
                        "dDurationMs": 2500,
                        "segs": [
                            {"utf8": "Neural "},
                            {"utf8": "networks ", "tOffsetMs": 400},
                            {"utf8": "learn patterns."},
                        ],
                    },
                    {
                        "tStartMs": 3100,
                        "dDurationMs": 1900,
                        "segs": [
                            {"utf8": "This is "},
                            {"utf8": "how backprop works."},
                        ],
                    },
                ]
            }
        )
        segments = parse_json3_segments(raw_json)
        assert len(segments) == 2
        assert segments[0].segment_index == 0
        assert segments[0].text == "Neural networks learn patterns."
        assert segments[0].start_second == 0.5
        assert segments[0].end_second == 3.0

        assert segments[1].segment_index == 1
        assert segments[1].text == "This is how backprop works."
        assert segments[1].start_second == 3.1
        assert segments[1].end_second == 5.0

    def test_parse_json3_invalid_json_raises(self) -> None:
        with pytest.raises(IntakeError, match="Failed to parse JSON3 subtitle payload"):
            parse_json3_segments("{not: valid json}")


# =====================================================================
# 4. MediaIntakeService Tests
# =====================================================================


class TestMediaIntakeService:
    """Test YouTube and local video intake service."""

    def test_extract_youtube_video_id(self) -> None:
        assert (
            extract_youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
            == "dQw4w9WgXcQ"
        )
        assert extract_youtube_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
        assert (
            extract_youtube_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ")
            == "dQw4w9WgXcQ"
        )

        with pytest.raises(IntakeError, match="must not be empty"):
            extract_youtube_video_id("")

        with pytest.raises(IntakeError, match="Invalid YouTube URL format"):
            extract_youtube_video_id("https://vimeo.com/123456789")

    def test_missing_yt_dlp_raises_intake_error(self) -> None:
        with patch("shutil.which", return_value=None):
            with patch.dict("sys.modules", {"yt_dlp": None}):
                with pytest.raises(IntakeError, match="yt-dlp executable not found"):
                    resolve_yt_dlp_executable(override_bin=None)

    def test_ingest_youtube_url_mocked_runner(self, tmp_path: Path) -> None:
        executed_cmds: list[list[str]] = []

        def mock_runner(cmd: list[str]) -> subprocess.CompletedProcess[str]:
            executed_cmds.append(cmd)
            # Create synthetic outputs in job directory
            job_dir = tmp_path / "yt_dQw4w9WgXcQ"
            job_dir.mkdir(parents=True, exist_ok=True)

            info_path = job_dir / "dQw4w9WgXcQ.info.json"
            info_path.write_text(
                json.dumps(
                    {
                        "title": "Rick Astley - Never Gonna Give You Up",
                        "duration": 212.0,
                        "width": 1920,
                        "height": 1080,
                    }
                ),
                encoding="utf-8",
            )

            vtt_path = job_dir / "dQw4w9WgXcQ.en.vtt"
            vtt_path.write_text(
                "WEBVTT\n\n00:00:01.000 --> 00:00:04.000\nNever gonna give you up\n",
                encoding="utf-8",
            )

            mp4_path = job_dir / "dQw4w9WgXcQ.mp4"
            mp4_path.write_bytes(b"\x00\x00\x00\x18ftypmp42")

            return subprocess.CompletedProcess(
                args=cmd, returncode=0, stdout="Mock download complete", stderr=""
            )

        service = MediaIntakeService(
            subprocess_runner=mock_runner, yt_dlp_bin="mock-yt-dlp"
        )
        contract = service.ingest_youtube_url(
            url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            workspace_dir=tmp_path,
        )

        assert len(executed_cmds) == 1
        assert contract.job_id == "yt_dQw4w9WgXcQ"
        assert contract.title == "Rick Astley - Never Gonna Give You Up"
        assert contract.duration_seconds == 212.0
        assert contract.transcript_source == "youtube_manual"
        assert len(contract.segments) == 1
        assert contract.segments[0].text == "Never gonna give you up"

    def test_ingest_local_video_with_sidecar(self, tmp_path: Path) -> None:
        local_video = tmp_path / "obs_recording.mp4"
        local_video.write_bytes(b"dummy video content")

        sidecar_vtt = tmp_path / "obs_recording.vtt"
        sidecar_vtt.write_text(
            "WEBVTT\n\n00:00:00.000 --> 00:00:05.000\nWelcome to this OBS clip tutorial\n",
            encoding="utf-8",
        )

        service = MediaIntakeService()
        contract = service.ingest_local_video(
            video_path=local_video,
            subtitle_path=sidecar_vtt,
            workspace_dir=tmp_path,
        )

        assert contract.job_id.startswith("local_obs_recording_")
        assert contract.transcript_source == "sidecar_vtt"
        assert len(contract.segments) == 1
        assert contract.segments[0].text == "Welcome to this OBS clip tutorial"
        assert contract.duration_seconds == 5.0

    def test_ingest_local_video_missing_file_raises(self, tmp_path: Path) -> None:
        service = MediaIntakeService()
        missing_video = tmp_path / "does_not_exist.mp4"

        with pytest.raises(IntakeError, match="Local video file not found"):
            service.ingest_local_video(missing_video, None, tmp_path)


# =====================================================================
# 5. Sliding-Window Chunker Tests
# =====================================================================


class TestSlidingWindowChunker:
    """Test memory-safe sliding-window transcript chunker."""

    def test_empty_segments_returns_empty_list(self) -> None:
        assert build_candidate_windows([]) == []

    def test_fallback_window_for_short_video(self) -> None:
        # Transcript with fewer than 40 words total
        short_segments = [
            TranscriptSegmentContract(
                segment_index=0,
                start_second=0.0,
                end_second=3.0,
                text="This is a very short video.",
            ),
            TranscriptSegmentContract(
                segment_index=1,
                start_second=3.0,
                end_second=6.0,
                text="It only has twelve words total in this clip.",
            ),
        ]
        windows = build_candidate_windows(short_segments, min_words=40)
        assert len(windows) == 1
        assert windows[0].window_id == "win_fallback_0000"
        assert windows[0].word_count == 15
        assert windows[0].segment_indices == (0, 1)

    def test_chunking_snaps_boundaries_and_overlaps(self) -> None:
        # Create 30 segments of 5s each = 150s total video
        # Each segment has 8 words
        segments: list[TranscriptSegmentContract] = []
        for i in range(30):
            start = i * 5.0
            end = start + 5.0
            text = f"Segment {i:02d} discussing machine learning architectures and transformer attention."
            segments.append(
                TranscriptSegmentContract(
                    segment_index=i,
                    start_second=start,
                    end_second=end,
                    text=text,
                )
            )

        # Window: 90s, overlap: 20s -> step = 70s
        windows = build_candidate_windows(
            segments, window_seconds=90.0, overlap_seconds=20.0, min_words=40
        )

        assert len(windows) >= 2
        w0 = windows[0]
        w1 = windows[1]

        # w0 starts at 0.0s, includes segments up to start_second < 90.0 (index 0 to 17, ending at 90.0s)
        assert w0.start_second == 0.0
        assert w0.end_second == 90.0
        assert w0.segment_indices[0] == 0

        # w1 step is 70s -> starts at segment with start_second >= 70.0 (index 14, start 70.0s)
        assert w1.start_second == 70.0
        # Overlap between w0 (0-90) and w1 (70-...) is 20s (70s -> 90s)
        assert w1.segment_indices[0] == 14
        assert w1.start_second < w0.end_second

    def test_synthetic_two_hour_transcript_performance(self) -> None:
        # 2 hours = 7200s. 2400 segments of 3s each
        segments: list[TranscriptSegmentContract] = []
        for i in range(2400):
            start = i * 3.0
            end = start + 3.0
            text = f"Topic item {i} explaining fast neural synthesis in deep reinforcement learning."
            segments.append(
                TranscriptSegmentContract(
                    segment_index=i,
                    start_second=start,
                    end_second=end,
                    text=text,
                )
            )

        t_start = time.perf_counter()
        windows = build_candidate_windows(
            segments, window_seconds=90.0, overlap_seconds=20.0, min_words=40
        )
        elapsed = time.perf_counter() - t_start

        # Must finish under 1.0 second (typically < 0.05s)
        assert elapsed < 1.0
        assert len(windows) > 50

        # Ensure all window word counts and words_per_second are positive
        for win in windows:
            assert win.word_count >= 40
            assert win.words_per_second > 0.0
            assert win.end_second > win.start_second
