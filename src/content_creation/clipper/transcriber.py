"""CPU-Optimized Local Whisper Transcriber for YouTube Clipper.

Provides offline-first speech-to-text transcription using faster-whisper on CPU,
normalizing raw speech segments into atomic TranscriptSegmentContract streams.
"""

from pathlib import Path
from typing import Any

from content_creation.clipper.intake import IntakeError
from content_creation.contracts.clipper import TranscriptSegmentContract


class TranscriptionError(IntakeError):
    """Raised when audio transcription fails or faster-whisper is unavailable."""

    pass


class LocalWhisperTranscriber:
    """CPU-friendly local transcriber leveraging faster-whisper.

    Features:
    - Lazy loading of faster-whisper to ensure zero import-time overhead.
    - CPU-optimized execution with int8 quantization and VAD filtering.
    - Lazy model caching across multiple batch calls.
    - Segment normalization: timestamp clamping, whitespace stripping, and monotonic ordering.
    """

    def __init__(
        self,
        model_size: str = "base.en",
        device: str = "cpu",
        compute_type: str = "int8",
        vad_filter: bool = True,
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.vad_filter = vad_filter
        self._model: Any = None

    def _get_model(self) -> Any:
        """Lazily load and cache the faster-whisper model."""
        if self._model is not None:
            return self._model

        try:
            from faster_whisper import WhisperModel  # type: ignore
        except ImportError as exc:
            raise TranscriptionError(
                "faster-whisper is not installed. Run: uv pip install faster-whisper"
            ) from exc

        try:
            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
            return self._model
        except Exception as exc:
            raise TranscriptionError(
                f"Failed to initialize faster-whisper model '{self.model_size}': {exc}"
            ) from exc

    def transcribe(self, media_path: Path) -> tuple[TranscriptSegmentContract, ...]:
        """Transcribe an audio/video file into normalized TranscriptSegmentContract items."""
        media = Path(media_path) if not isinstance(media_path, Path) else media_path
        if not media.exists():
            raise TranscriptionError(f"Media file not found for transcription: {media}")

        model = self._get_model()

        try:
            segments_gen, _info = model.transcribe(
                str(media),
                vad_filter=self.vad_filter,
            )
            raw_segments = list(segments_gen)
        except TranscriptionError:
            raise
        except Exception as exc:
            raise TranscriptionError(
                f"Transcription failed for {media.name}: {exc}"
            ) from exc

        normalized_segments: list[TranscriptSegmentContract] = []

        for seg in raw_segments:
            raw_text = getattr(seg, "text", "")
            cleaned_text = " ".join(str(raw_text).split()).strip()
            if not cleaned_text:
                continue

            start_sec = max(0.0, round(float(getattr(seg, "start", 0.0)), 3))
            end_sec = round(float(getattr(seg, "end", 0.0)), 3)

            # Enforce non-overlapping monotonic start relative to previous segment
            if normalized_segments:
                prev_end = normalized_segments[-1].end_second
                if start_sec < prev_end:
                    start_sec = prev_end

            # Clamp end_sec strictly greater than start_sec
            if end_sec <= start_sec:
                end_sec = round(start_sec + 0.1, 3)

            normalized_segments.append(
                TranscriptSegmentContract(
                    segment_index=len(normalized_segments),
                    start_second=start_sec,
                    end_second=end_sec,
                    text=cleaned_text,
                )
            )

        if not normalized_segments:
            raise TranscriptionError(
                f"Transcription yielded zero speech segments for {media.name}"
            )

        return tuple(normalized_segments)

    def __call__(self, media_path: Path) -> tuple[TranscriptSegmentContract, ...]:
        """Convenience callable interface."""
        return self.transcribe(media_path)
