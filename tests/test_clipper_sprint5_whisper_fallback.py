"""Unit tests for Sprint 5: Local faster-whisper Transcription Fallback.

100% offline, zero network dependencies, executing with high signal and fast performance.
Mocks faster_whisper to avoid model downloads, verifying CPU configuration,
segment normalization, lazy model caching, and fallback integration in MediaIntakeService.
"""

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from content_creation.clipper.intake import IntakeError, MediaIntakeService
from content_creation.clipper.transcriber import (
    LocalWhisperTranscriber,
    TranscriptionError,
)
from content_creation.contracts.clipper import TranscriptSegmentContract


@dataclass
class _MockWhisperSegment:
    start: float
    end: float
    text: str


# =====================================================================
# 1. LocalWhisperTranscriber Unit Tests
# =====================================================================


class TestLocalWhisperTranscriber:
    """Test CPU-optimized LocalWhisperTranscriber configuration and normalization."""

    def test_transcriber_cpu_defaults_and_segment_normalization(
        self, tmp_path: Path
    ) -> None:
        """Verify model initialization with CPU/int8 defaults, VAD filtering, and segment normalization."""
        video_path = tmp_path / "test_clip.mp4"
        video_path.write_bytes(b"\x00\x00\x00\x18ftypmp42")

        mock_raw_segments = [
            _MockWhisperSegment(
                start=0.0, end=2.541, text="  Welcome to the lecture.  "
            ),
            _MockWhisperSegment(start=2.541, end=3.100, text="   "),  # Empty whitespace
            _MockWhisperSegment(
                start=2.000, end=5.200, text="Today we discuss transformers."
            ),  # Overlapping start (< 2.541)
            _MockWhisperSegment(
                start=5.200, end=5.200, text="Zero duration note"
            ),  # end <= start (clamped)
        ]

        mock_model_instance = MagicMock()
        mock_model_instance.transcribe.return_value = (
            iter(mock_raw_segments),
            MagicMock(),
        )

        mock_whisper_module = MagicMock()
        mock_whisper_module.WhisperModel.return_value = mock_model_instance

        with patch.dict("sys.modules", {"faster_whisper": mock_whisper_module}):
            transcriber = LocalWhisperTranscriber(
                model_size="base.en",
                device="cpu",
                compute_type="int8",
                vad_filter=True,
            )

            segments = transcriber.transcribe(video_path)

            # Model initialized with CPU parameters
            mock_whisper_module.WhisperModel.assert_called_once_with(
                "base.en",
                device="cpu",
                compute_type="int8",
            )
            mock_model_instance.transcribe.assert_called_once_with(
                str(video_path),
                vad_filter=True,
            )

            # Validated segment normalization
            assert len(segments) == 3  # Empty whitespace cue dropped

            # Segment 0
            assert segments[0].segment_index == 0
            assert segments[0].start_second == 0.0
            assert segments[0].end_second == 2.541
            assert segments[0].text == "Welcome to the lecture."

            # Segment 1 (start snapped to prev_end 2.541)
            assert segments[1].segment_index == 1
            assert segments[1].start_second == 2.541
            assert segments[1].end_second == 5.2
            assert segments[1].text == "Today we discuss transformers."

            # Segment 2 (end clamped strictly > start)
            assert segments[2].segment_index == 2
            assert segments[2].start_second == 5.2
            assert segments[2].end_second == 5.3
            assert segments[2].text == "Zero duration note"

            # All returned contracts satisfy TranscriptSegmentContract
            for s in segments:
                assert isinstance(s, TranscriptSegmentContract)
                assert s.end_second > s.start_second

    def test_missing_faster_whisper_raises_transcription_error(
        self, tmp_path: Path
    ) -> None:
        """Verify missing faster-whisper raises actionable TranscriptionError."""
        video_path = tmp_path / "test_clip.mp4"
        video_path.write_bytes(b"\x00\x00\x00\x18ftypmp42")

        with patch.dict("sys.modules", {"faster_whisper": None}):
            transcriber = LocalWhisperTranscriber()
            with pytest.raises(
                TranscriptionError,
                match=r"faster-whisper is not installed\. Run: uv pip install faster-whisper",
            ):
                transcriber.transcribe(video_path)

    def test_transcriber_reuses_cached_model(self, tmp_path: Path) -> None:
        """Verify LocalWhisperTranscriber caches model instance across multiple calls."""
        video1 = tmp_path / "v1.mp4"
        video1.write_bytes(b"data1")
        video2 = tmp_path / "v2.mp4"
        video2.write_bytes(b"data2")

        mock_model_instance = MagicMock()
        mock_model_instance.transcribe.side_effect = lambda *args, **kwargs: (
            [_MockWhisperSegment(start=0.0, end=1.0, text="Speech")],
            MagicMock(),
        )

        mock_whisper_module = MagicMock()
        mock_whisper_module.WhisperModel.return_value = mock_model_instance

        with patch.dict("sys.modules", {"faster_whisper": mock_whisper_module}):
            transcriber = LocalWhisperTranscriber()

            transcriber.transcribe(video1)
            transcriber.transcribe(video2)

            # WhisperModel loaded only once
            assert mock_whisper_module.WhisperModel.call_count == 1
            assert mock_model_instance.transcribe.call_count == 2

    def test_transcriber_rejects_missing_file(self, tmp_path: Path) -> None:
        """Verify non-existent file raises TranscriptionError without loading model."""
        missing = tmp_path / "nonexistent.mp4"
        transcriber = LocalWhisperTranscriber()

        with pytest.raises(TranscriptionError, match="Media file not found"):
            transcriber.transcribe(missing)

    def test_transcriber_zero_speech_segments_raises(self, tmp_path: Path) -> None:
        """Verify transcribing silence/noise with 0 valid segments raises TranscriptionError."""
        video_path = tmp_path / "silent.mp4"
        video_path.write_bytes(b"data")

        mock_model_instance = MagicMock()
        # Returns only blank text segments
        mock_model_instance.transcribe.return_value = (
            iter([_MockWhisperSegment(start=0.0, end=1.0, text="   ")]),
            MagicMock(),
        )

        mock_whisper_module = MagicMock()
        mock_whisper_module.WhisperModel.return_value = mock_model_instance

        with patch.dict("sys.modules", {"faster_whisper": mock_whisper_module}):
            transcriber = LocalWhisperTranscriber()
            with pytest.raises(
                TranscriptionError, match="yielded zero speech segments"
            ):
                transcriber.transcribe(video_path)

    def test_transcriber_callable_interface(self, tmp_path: Path) -> None:
        """Verify transcriber is directly callable like a function."""
        video_path = tmp_path / "callable.mp4"
        video_path.write_bytes(b"data")

        mock_model_instance = MagicMock()
        mock_model_instance.transcribe.return_value = (
            iter([_MockWhisperSegment(start=0.0, end=1.0, text="Hello world")]),
            MagicMock(),
        )

        mock_whisper_module = MagicMock()
        mock_whisper_module.WhisperModel.return_value = mock_model_instance

        with patch.dict("sys.modules", {"faster_whisper": mock_whisper_module}):
            transcriber = LocalWhisperTranscriber()
            res = transcriber(video_path)
            assert len(res) == 1
            assert res[0].text == "Hello world"


# =====================================================================
# 2. MediaIntakeService Whisper Fallback Integration Tests
# =====================================================================


class TestMediaIntakeServiceWhisperFallback:
    """Test MediaIntakeService automatic transcription fallback for YouTube and local video."""

    def test_ingest_youtube_url_skips_whisper_when_subtitles_exist(
        self, tmp_path: Path
    ) -> None:
        """Verify Whisper is not called when YouTube subtitles (.vtt) are downloaded."""

        def mock_runner(cmd: list[str]) -> subprocess.CompletedProcess[str]:
            job_dir = tmp_path / "yt_dQw4w9WgXcQ"
            job_dir.mkdir(parents=True, exist_ok=True)

            (job_dir / "dQw4w9WgXcQ.info.json").write_text(
                json.dumps({"title": "Test Title", "duration": 100.0}), encoding="utf-8"
            )
            (job_dir / "dQw4w9WgXcQ.en.vtt").write_text(
                "WEBVTT\n\n00:00:00.000 --> 00:00:04.000\nDownloaded subtitle cue\n",
                encoding="utf-8",
            )
            (job_dir / "dQw4w9WgXcQ.mp4").write_bytes(b"mock video bytes")

            return subprocess.CompletedProcess(
                args=cmd, returncode=0, stdout="", stderr=""
            )

        mock_transcriber = MagicMock()
        service = MediaIntakeService(
            subprocess_runner=mock_runner,
            yt_dlp_bin="mock-yt-dlp",
            transcriber=mock_transcriber,
            enable_whisper_fallback=True,
        )

        contract = service.ingest_youtube_url(
            url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            workspace_dir=tmp_path,
        )

        assert contract.transcript_source == "youtube_manual"
        assert len(contract.segments) == 1
        assert contract.segments[0].text == "Downloaded subtitle cue"
        mock_transcriber.assert_not_called()

    def test_ingest_youtube_url_falls_back_to_whisper_when_no_subtitles(
        self, tmp_path: Path
    ) -> None:
        """Verify Whisper is automatically triggered when yt-dlp produces no subtitles."""

        def mock_runner(cmd: list[str]) -> subprocess.CompletedProcess[str]:
            job_dir = tmp_path / "yt_dQw4w9WgXcQ"
            job_dir.mkdir(parents=True, exist_ok=True)

            (job_dir / "dQw4w9WgXcQ.info.json").write_text(
                json.dumps({"title": "No Subs Video", "duration": 45.0}),
                encoding="utf-8",
            )
            # Only video is produced, no .vtt or .json3
            (job_dir / "dQw4w9WgXcQ.mp4").write_bytes(b"mock video bytes")

            return subprocess.CompletedProcess(
                args=cmd, returncode=0, stdout="", stderr=""
            )

        whisper_output = (
            TranscriptSegmentContract(
                segment_index=0,
                start_second=1.0,
                end_second=4.5,
                text="Transcribed speech from raw video",
            ),
        )
        mock_transcriber = MagicMock(return_value=whisper_output)

        service = MediaIntakeService(
            subprocess_runner=mock_runner,
            yt_dlp_bin="mock-yt-dlp",
            transcriber=mock_transcriber,
            enable_whisper_fallback=True,
        )

        contract = service.ingest_youtube_url(
            url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            workspace_dir=tmp_path,
        )

        assert contract.transcript_source == "local_whisper"
        assert len(contract.segments) == 1
        assert contract.segments[0].text == "Transcribed speech from raw video"
        mock_transcriber.assert_called_once()
        # Verify transcribed path was the downloaded mp4
        called_path = mock_transcriber.call_args[0][0]
        assert called_path.name == "dQw4w9WgXcQ.mp4"

    def test_ingest_youtube_url_no_subtitles_and_fallback_disabled_raises(
        self, tmp_path: Path
    ) -> None:
        """Verify IntakeError is raised when subtitles are missing and Whisper fallback is disabled."""

        def mock_runner(cmd: list[str]) -> subprocess.CompletedProcess[str]:
            job_dir = tmp_path / "yt_dQw4w9WgXcQ"
            job_dir.mkdir(parents=True, exist_ok=True)
            (job_dir / "dQw4w9WgXcQ.mp4").write_bytes(b"mock video bytes")
            return subprocess.CompletedProcess(
                args=cmd, returncode=0, stdout="", stderr=""
            )

        service = MediaIntakeService(
            subprocess_runner=mock_runner,
            yt_dlp_bin="mock-yt-dlp",
            enable_whisper_fallback=False,
        )

        with pytest.raises(
            IntakeError,
            match=r"No subtitles found for YouTube video dQw4w9WgXcQ and local Whisper fallback is disabled",
        ):
            service.ingest_youtube_url(
                url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                workspace_dir=tmp_path,
            )

    def test_ingest_local_video_transcribes_raw_video_when_no_sidecar(
        self, tmp_path: Path
    ) -> None:
        """Verify ingest_local_video automatically transcribes local .mp4 when subtitle_path is None."""
        raw_video = tmp_path / "obs_recording.mp4"
        raw_video.write_bytes(b"mock obs mp4 stream")

        whisper_output = (
            TranscriptSegmentContract(
                segment_index=0,
                start_second=0.5,
                end_second=3.8,
                text="Local microphone commentary",
            ),
        )
        mock_transcriber = MagicMock(return_value=whisper_output)

        service = MediaIntakeService(
            transcriber=mock_transcriber,
            enable_whisper_fallback=True,
        )

        contract = service.ingest_local_video(
            video_path=raw_video,
            subtitle_path=None,
            workspace_dir=tmp_path,
        )

        assert contract.transcript_source == "local_whisper"
        assert len(contract.segments) == 1
        assert contract.segments[0].text == "Local microphone commentary"
        assert contract.duration_seconds == 3.8
        mock_transcriber.assert_called_once_with(raw_video)

    def test_ingest_local_video_no_sidecar_and_fallback_disabled_raises(
        self, tmp_path: Path
    ) -> None:
        """Verify ingest_local_video raises IntakeError when subtitle_path is None and fallback is disabled."""
        raw_video = tmp_path / "obs_recording.mp4"
        raw_video.write_bytes(b"mock obs mp4 stream")

        service = MediaIntakeService(enable_whisper_fallback=False)

        with pytest.raises(
            IntakeError,
            match=r"No subtitle sidecar provided for local video 'obs_recording\.mp4' and local Whisper fallback is disabled",
        ):
            service.ingest_local_video(
                video_path=raw_video,
                subtitle_path=None,
                workspace_dir=tmp_path,
            )

    def test_ingest_local_video_uses_sidecar_when_provided(
        self, tmp_path: Path
    ) -> None:
        """Verify ingest_local_video prefers sidecar subtitles over Whisper when provided."""
        raw_video = tmp_path / "obs_recording.mp4"
        raw_video.write_bytes(b"mock video")

        sidecar = tmp_path / "obs_recording.vtt"
        sidecar.write_text(
            "WEBVTT\n\n00:00:01.000 --> 00:00:04.000\nFrom sidecar file\n",
            encoding="utf-8",
        )

        mock_transcriber = MagicMock()
        service = MediaIntakeService(
            transcriber=mock_transcriber,
            enable_whisper_fallback=True,
        )

        contract = service.ingest_local_video(
            video_path=raw_video,
            subtitle_path=sidecar,
            workspace_dir=tmp_path,
        )

        assert contract.transcript_source == "sidecar_vtt"
        assert len(contract.segments) == 1
        assert contract.segments[0].text == "From sidecar file"
        mock_transcriber.assert_not_called()
