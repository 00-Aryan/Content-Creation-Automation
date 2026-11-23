"""Local yt-dlp Media & Subtitle Intake Service (Lane 0 / Ingestion).

Provides offline-safe YouTube and local video intake services, parsing WebVTT
and JSON3 subtitles into normalized TranscriptSegmentContract streams.
"""

import html
import json
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any, Callable, Literal, Sequence

from content_creation.contracts.clipper import (
    TranscriptSegmentContract,
    VideoSourceContract,
)

TAG_REGEX = re.compile(r"<[^>]+>")
MUSIC_REGEX = re.compile(
    r"\[(?:Music|Applause|Laughter|Cheering|Silence|Loud music)\]|[\u266a\u266b]",
    re.IGNORECASE,
)
TIMING_REGEX = re.compile(
    r"^((?:(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})|(?:\d{2}:\d{2}[.,]\d{3}))\s*-->\s*"
    r"((?:(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})|(?:\d{2}:\d{2}[.,]\d{3}))"
)
YOUTUBE_URL_PATTERNS = [
    re.compile(
        r"^(?:https?:\/\/)?(?:www\.|m\.)?youtube\.com\/watch\?.*v=([a-zA-Z0-9_-]{11})"
    ),
    re.compile(
        r"^(?:https?:\/\/)?(?:www\.|m\.)?youtube\.com\/shorts\/([a-zA-Z0-9_-]{11})"
    ),
    re.compile(
        r"^(?:https?:\/\/)?(?:www\.|m\.)?youtube\.com\/embed\/([a-zA-Z0-9_-]{11})"
    ),
    re.compile(
        r"^(?:https?:\/\/)?(?:www\.|m\.)?youtube\.com\/live\/([a-zA-Z0-9_-]{11})"
    ),
    re.compile(r"^(?:https?:\/\/)?youtu\.be\/([a-zA-Z0-9_-]{11})"),
]


class IntakeError(Exception):
    """Raised when video or subtitle intake fails or invalid inputs are provided."""

    pass


def _parse_timestamp(ts_str: str) -> float:
    """Parse WebVTT or SRT timestamp string into total seconds float."""
    ts = ts_str.strip().replace(",", ".")
    parts = ts.split(":")
    if len(parts) == 3:
        h, m, s = parts
        return int(h) * 3600 + int(m) * 60 + float(s)
    elif len(parts) == 2:
        m, s = parts
        return int(m) * 60 + float(s)
    return float(ts)


def _clean_cue_text(raw_text: str) -> str:
    """Strip WebVTT tags (<c>, <b>, inline timestamps), music/sound markers, and zero-width characters."""
    cleaned = TAG_REGEX.sub("", raw_text)
    cleaned = MUSIC_REGEX.sub("", cleaned)
    cleaned = html.unescape(cleaned)
    # Remove zero-width spaces / BOM characters inserted by YouTube auto-caption rolling cues
    cleaned = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", cleaned)
    return " ".join(cleaned.split()).strip()


def parse_vtt_segments(raw_vtt: str) -> tuple[TranscriptSegmentContract, ...]:
    """Parse WebVTT content into normalized, deduplicated chronological transcript segments.

    Strips cue formatting tags, drops empty/music cues, and deduplicates rolling
    lines typical in YouTube auto-captions.
    """
    if not raw_vtt or not raw_vtt.strip():
        return ()

    lines = raw_vtt.splitlines()
    segments: list[TranscriptSegmentContract] = []
    last_emitted_line: str = ""

    i = 0
    total_lines = len(lines)

    while i < total_lines:
        line = lines[i].strip()
        timing_match = TIMING_REGEX.match(line)
        if not timing_match:
            i += 1
            continue

        start_sec = _parse_timestamp(timing_match.group(1))
        end_sec = _parse_timestamp(timing_match.group(2))
        i += 1

        # Collect cue text lines until blank line or next cue
        cue_raw_lines: list[str] = []
        while (
            i < total_lines
            and lines[i].strip()
            and not TIMING_REGEX.match(lines[i].strip())
        ):
            cue_raw_lines.append(lines[i])
            i += 1

        cleaned_lines = [_clean_cue_text(cl) for cl in cue_raw_lines]
        cleaned_lines = [cl for cl in cleaned_lines if cl]

        if not cleaned_lines:
            continue

        # Deduplicate rolling lines from YouTube auto-captions
        if last_emitted_line and cleaned_lines[0] == last_emitted_line:
            cleaned_lines = cleaned_lines[1:]

        if not cleaned_lines:
            # Overlapping cue had no new text; extend previous segment end time if appropriate
            if segments:
                prev = segments[-1]
                if end_sec > prev.end_second:
                    segments[-1] = TranscriptSegmentContract(
                        segment_index=prev.segment_index,
                        start_second=prev.start_second,
                        end_second=end_sec,
                        text=prev.text,
                    )
            continue

        cue_text = " ".join(cleaned_lines).strip()
        if not cue_text:
            continue

        if end_sec <= start_sec:
            end_sec = start_sec + 0.1

        # Check if identical to previous segment
        if segments and segments[-1].text == cue_text:
            prev = segments[-1]
            segments[-1] = TranscriptSegmentContract(
                segment_index=prev.segment_index,
                start_second=prev.start_second,
                end_second=max(prev.end_second, end_sec),
                text=prev.text,
            )
        else:
            segments.append(
                TranscriptSegmentContract(
                    segment_index=len(segments),
                    start_second=start_sec,
                    end_second=end_sec,
                    text=cue_text,
                )
            )

        last_emitted_line = cleaned_lines[-1]

    # Re-index to ensure strictly continuous 0-based indices
    return tuple(
        TranscriptSegmentContract(
            segment_index=idx,
            start_second=s.start_second,
            end_second=s.end_second,
            text=s.text,
        )
        for idx, s in enumerate(segments)
    )


def parse_json3_segments(raw_json: str) -> tuple[TranscriptSegmentContract, ...]:
    """Parse YouTube JSON3 subtitle format into TranscriptSegmentContract items."""
    if not raw_json or not raw_json.strip():
        return ()

    try:
        data = json.loads(raw_json)
    except Exception as e:
        raise IntakeError(f"Failed to parse JSON3 subtitle payload: {e}") from e

    events = data.get("events", [])
    segments: list[TranscriptSegmentContract] = []

    for event in events:
        if "segs" not in event:
            continue

        text_parts = [s.get("utf8", "") for s in event.get("segs", []) if "utf8" in s]
        raw_text = "".join(text_parts)
        cleaned_text = _clean_cue_text(raw_text)

        if not cleaned_text:
            continue

        start_ms = event.get("tStartMs", 0)
        dur_ms = event.get("dDurationMs", 0)
        if dur_ms <= 0:
            dur_ms = 1000

        start_sec = round(start_ms / 1000.0, 3)
        end_sec = round((start_ms + dur_ms) / 1000.0, 3)
        if end_sec <= start_sec:
            end_sec = start_sec + 0.1

        if segments and segments[-1].text == cleaned_text:
            prev = segments[-1]
            segments[-1] = TranscriptSegmentContract(
                segment_index=prev.segment_index,
                start_second=prev.start_second,
                end_second=max(prev.end_second, end_sec),
                text=prev.text,
            )
        else:
            segments.append(
                TranscriptSegmentContract(
                    segment_index=len(segments),
                    start_second=start_sec,
                    end_second=end_sec,
                    text=cleaned_text,
                )
            )

    return tuple(
        TranscriptSegmentContract(
            segment_index=idx,
            start_second=s.start_second,
            end_second=s.end_second,
            text=s.text,
        )
        for idx, s in enumerate(segments)
    )


def extract_youtube_video_id(url: str) -> str:
    """Validate YouTube URL format cleanly and return video ID, or raise IntakeError."""
    if not url or not isinstance(url, str) or not url.strip():
        raise IntakeError("YouTube URL must not be empty")

    clean_url = url.strip()
    for pattern in YOUTUBE_URL_PATTERNS:
        match = pattern.search(clean_url)
        if match:
            return match.group(1)

    raise IntakeError(f"Invalid YouTube URL format: {url}")


def resolve_yt_dlp_executable(override_bin: str | None = None) -> list[str]:
    """Resolve yt-dlp executable or Python module prefix."""
    if override_bin:
        return [override_bin]

    which_bin = shutil.which("yt-dlp")
    if which_bin:
        return [which_bin]

    # Check if yt_dlp module is installed and runnable
    try:
        import yt_dlp  # type: ignore # noqa: F401

        return [sys.executable, "-m", "yt_dlp"]
    except ImportError:
        pass

    raise IntakeError(
        "yt-dlp executable not found on system PATH and yt_dlp module is not installed"
    )


class MediaIntakeService:
    """Service handling YouTube downloading and local video sidecar ingestion."""

    def __init__(
        self,
        subprocess_runner: (
            Callable[[list[str]], subprocess.CompletedProcess[Any]] | None
        ) = None,
        yt_dlp_bin: str | None = None,
        transcriber: (
            Callable[[Path], Sequence[TranscriptSegmentContract]] | None
        ) = None,
        enable_whisper_fallback: bool = True,
    ) -> None:
        self._runner = subprocess_runner
        self._yt_dlp_bin = yt_dlp_bin
        self._enable_whisper_fallback = enable_whisper_fallback
        if transcriber is None and enable_whisper_fallback:
            from content_creation.clipper.transcriber import LocalWhisperTranscriber

            self._transcriber: (
                Callable[[Path], Sequence[TranscriptSegmentContract]] | None
            ) = LocalWhisperTranscriber()
        else:
            self._transcriber = transcriber

    def ingest_youtube_url(
        self,
        url: str,
        workspace_dir: Path,
        max_height: int = 1080,
    ) -> VideoSourceContract:
        """Download metadata, subtitles, and video from YouTube via yt-dlp."""
        video_id = extract_youtube_video_id(url)
        cmd_prefix = resolve_yt_dlp_executable(self._yt_dlp_bin)

        job_id = f"yt_{video_id}"
        job_dir = workspace_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        cmd = [
            *cmd_prefix,
            "--write-info-json",
            "--write-subs",
            "--write-auto-subs",
            "--sub-format",
            "vtt/json3",
            "--sub-lang",
            "en",
            "-f",
            f"bestvideo[height<={max_height}][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "--merge-output-format",
            "mp4",
            "-o",
            str(job_dir / "%(id)s.%(ext)s"),
            url,
        ]

        runner = self._runner or (
            lambda c: subprocess.run(c, capture_output=True, text=True, check=True)
        )

        try:
            res = runner(cmd)
            if hasattr(res, "returncode") and res.returncode != 0:
                err = getattr(res, "stderr", "") or f"exit code {res.returncode}"
                raise IntakeError(f"yt-dlp command failed: {err}")
        except Exception as e:
            if isinstance(e, IntakeError):
                raise
            raise IntakeError(f"Failed running yt-dlp intake: {e}") from e

        # 1. Parse metadata JSON
        info_files = list(job_dir.glob("*.info.json"))
        title = f"YouTube Video {video_id}"
        duration_seconds = 0.0
        width = None
        height = None

        if info_files:
            try:
                info_data = json.loads(info_files[0].read_text(encoding="utf-8"))
                title = info_data.get("title", title)
                duration_seconds = float(info_data.get("duration", 0.0))
                width = info_data.get("width")
                height = info_data.get("height")
            except Exception:
                pass

        # 2. Parse subtitles
        vtt_files = list(job_dir.glob("*.vtt"))
        json3_files = list(job_dir.glob("*.json3"))
        segments: tuple[TranscriptSegmentContract, ...] = ()
        transcript_source: Literal[
            "youtube_manual", "youtube_auto", "local_whisper", "sidecar_vtt"
        ] = "local_whisper"

        if vtt_files:
            # Prioritize manual subtitles over auto-generated
            selected_vtt = vtt_files[0]
            for vf in vtt_files:
                if ".auto." not in vf.name:
                    selected_vtt = vf
                    break
            raw_vtt = selected_vtt.read_text(encoding="utf-8")
            segments = parse_vtt_segments(raw_vtt)
            transcript_source = (
                "youtube_auto" if ".auto." in selected_vtt.name else "youtube_manual"
            )
        elif json3_files:
            raw_json = json3_files[0].read_text(encoding="utf-8")
            segments = parse_json3_segments(raw_json)
            transcript_source = "youtube_auto"

        # 3. Locate source MP4
        mp4_files = [
            f for f in job_dir.glob("*.mp4") if not f.name.endswith(".temp.mp4")
        ]
        local_video_path = (
            str(mp4_files[0]) if mp4_files else str(job_dir / f"{video_id}.mp4")
        )

        # 4. Fallback to local Whisper if no subtitles were found or parsed segments are empty
        if not segments:
            if self._enable_whisper_fallback and self._transcriber is not None:
                video_file = Path(local_video_path)
                if not video_file.exists():
                    raise IntakeError(
                        f"Video file not found for local Whisper fallback: {local_video_path}"
                    )
                try:
                    transcribed = self._transcriber(video_file)
                    segments = tuple(transcribed)
                    transcript_source = "local_whisper"
                except Exception as exc:
                    if isinstance(exc, IntakeError):
                        raise
                    raise IntakeError(
                        f"Local Whisper transcription failed for {video_id}: {exc}"
                    ) from exc
            else:
                raise IntakeError(
                    f"No subtitles found for YouTube video {video_id} and local Whisper fallback is disabled"
                )

        if not segments:
            raise IntakeError(
                f"No transcript segments produced for YouTube video {video_id}"
            )

        if duration_seconds <= 0.0:
            if segments:
                duration_seconds = max(s.end_second for s in segments)
            else:
                duration_seconds = 1.0

        return VideoSourceContract(
            job_id=job_id,
            source_url=url,
            local_video_path=local_video_path,
            title=title,
            duration_seconds=duration_seconds,
            width=width,
            height=height,
            transcript_source=transcript_source,
            segments=segments,
        )

    def ingest_local_video(
        self,
        video_path: Path,
        subtitle_path: Path | None,
        workspace_dir: Path,
    ) -> VideoSourceContract:
        """Ingest a local video file with optional VTT/SRT/JSON3 sidecar subtitles."""
        if not video_path.exists():
            raise IntakeError(f"Local video file not found: {video_path}")

        job_id = f"local_{video_path.stem}_{uuid.uuid4().hex[:8]}"
        job_dir = workspace_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        segments: tuple[TranscriptSegmentContract, ...] = ()
        transcript_source: Literal[
            "youtube_manual", "youtube_auto", "local_whisper", "sidecar_vtt"
        ] = "local_whisper"

        if subtitle_path is not None:
            if not subtitle_path.exists():
                raise IntakeError(f"Subtitle sidecar file not found: {subtitle_path}")
            raw = subtitle_path.read_text(encoding="utf-8")
            if subtitle_path.suffix.lower() == ".json3":
                segments = parse_json3_segments(raw)
            else:
                segments = parse_vtt_segments(raw)
            transcript_source = "sidecar_vtt"
        else:
            if self._enable_whisper_fallback and self._transcriber is not None:
                try:
                    transcribed = self._transcriber(video_path)
                    segments = tuple(transcribed)
                    transcript_source = "local_whisper"
                except Exception as exc:
                    if isinstance(exc, IntakeError):
                        raise
                    raise IntakeError(
                        f"Local Whisper transcription failed for '{video_path.name}': {exc}"
                    ) from exc
            else:
                raise IntakeError(
                    f"No subtitle sidecar provided for local video '{video_path.name}' and local Whisper fallback is disabled"
                )

        if not segments:
            raise IntakeError(
                f"No transcript segments produced for local video '{video_path.name}'"
            )

        duration_seconds = 0.0
        if segments:
            duration_seconds = max(s.end_second for s in segments)
        else:
            duration_seconds = 60.0

        return VideoSourceContract(
            job_id=job_id,
            source_url=None,
            local_video_path=str(video_path.resolve()),
            title=video_path.stem.replace("_", " ").title(),
            duration_seconds=duration_seconds,
            width=None,
            height=None,
            transcript_source=transcript_source,
            segments=segments,
        )


def extract_youtube_heatmap_from_job(
    job_dir: Path,
) -> tuple[tuple[float, float, float], ...]:
    """Surface YouTube viewer retention heatmap metadata from yt-dlp info.json if available."""
    info_files = list(job_dir.glob("*.info.json"))
    if not info_files:
        return ()
    try:
        data = json.loads(info_files[0].read_text(encoding="utf-8"))
        from content_creation.clipper.signals import parse_youtube_heatmap

        return parse_youtube_heatmap(data)
    except Exception:
        return ()
