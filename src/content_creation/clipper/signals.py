"""CPU-Only Audio & Visual Signal Extractor for Video RAG Foundation.

Extracts DSP signals (RMS volume, silence intervals, zero-crossing rate variance,
and scene cut transitions) using FFmpeg and stdlib wave + numpy, with zero GPU
or PyTorch dependencies.
"""

import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any, Callable

import numpy as np

from content_creation.contracts.video_rag import BatchRawSignalsContract

SILENCE_START_RE = re.compile(r"silence_start:\s*(-?\d+(?:\.\d+)?)")
SILENCE_END_RE = re.compile(r"silence_end:\s*(-?\d+(?:\.\d+)?)")
PTS_TIME_RE = re.compile(r"pts_time:\s*(-?\d+(?:\.\d+)?)")
RMS_LEVEL_RE = re.compile(
    r"lavfi\.astats\.Overall\.RMS_level\s*=\s*(-?inf|-?\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
SHOWINFO_PTS_RE = re.compile(r"pts_time:\s*(-?\d+(?:\.\d+)?)")


# =====================================================================
# Pure Parsers (100% Offline Testable)
# =====================================================================


def parse_silencedetect_output(
    stderr_text: str, offset_second: float = 0.0
) -> tuple[tuple[float, float], ...]:
    """Parse FFmpeg silencedetect output into (start_second, end_second) intervals."""
    if not stderr_text:
        return ()

    intervals: list[tuple[float, float]] = []
    current_start: float | None = None

    for line in stderr_text.splitlines():
        m_start = SILENCE_START_RE.search(line)
        if m_start:
            current_start = float(m_start.group(1))

        m_end = SILENCE_END_RE.search(line)
        if m_end and current_start is not None:
            end_val = float(m_end.group(1))
            intervals.append(
                (
                    round(current_start + offset_second, 3),
                    round(end_val + offset_second, 3),
                )
            )
            current_start = None

    return tuple(intervals)


def parse_astats_rms_output(
    output_text: str, offset_second: float = 0.0
) -> tuple[tuple[float, float], ...]:
    """Parse FFmpeg astats ametadata output into (timestamp_second, rms_db) frame pairs.

    Clamps -inf and missing levels safely to -90.0 dB.
    """
    if not output_text:
        return ()

    frames: list[tuple[float, float]] = []
    current_pts: float | None = None

    for line in output_text.splitlines():
        m_pts = PTS_TIME_RE.search(line)
        if m_pts:
            current_pts = float(m_pts.group(1))

        m_rms = RMS_LEVEL_RE.search(line)
        if m_rms and current_pts is not None:
            raw_rms = m_rms.group(1).lower()
            if "-inf" in raw_rms or raw_rms == "inf":
                rms_val = -90.0
            else:
                try:
                    rms_val = float(raw_rms)
                except ValueError:
                    rms_val = -90.0
            frames.append((round(current_pts + offset_second, 3), round(rms_val, 3)))
            current_pts = None

    return tuple(frames)


def parse_scene_timestamps_output(
    stderr_text: str, offset_second: float = 0.0
) -> tuple[float, ...]:
    """Parse FFmpeg showinfo scene detection output into sorted unique timestamps."""
    if not stderr_text:
        return ()

    timestamps: set[float] = set()

    for line in stderr_text.splitlines():
        if "showinfo" in line or "pts:" in line:
            m = SHOWINFO_PTS_RE.search(line)
            if m:
                ts = float(m.group(1))
                timestamps.add(round(ts + offset_second, 3))

    return tuple(sorted(timestamps))


def compute_pcm_zcr_variance(wav_path: Path, frame_seconds: float = 1.0) -> float:
    """Compute Zero-Crossing Rate (ZCR) variance across 1-second frames from a mono WAV.

    Reads 16 kHz mono WAV via stdlib wave + numpy. Returns 0.0 for empty/short audio.
    """
    wav = Path(wav_path)
    if not wav.exists() or wav.stat().st_size == 0:
        return 0.0

    try:
        with wave.open(str(wav), "rb") as wf:
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            n_frames = wf.getnframes()
            if n_frames == 0 or framerate == 0:
                return 0.0
            raw_bytes = wf.readframes(n_frames)
    except Exception:
        return 0.0

    dtype: Any
    if sampwidth == 2:
        dtype = np.int16
    elif sampwidth == 4:
        dtype = np.int32
    elif sampwidth == 1:
        dtype = np.uint8
    else:
        return 0.0

    samples = np.frombuffer(raw_bytes, dtype=dtype)
    if n_channels > 1:
        samples = samples[::n_channels]

    if len(samples) == 0:
        return 0.0

    frame_len = int(framerate * frame_seconds)
    if frame_len <= 1 or len(samples) < frame_len * 2:
        return 0.0

    num_frames = len(samples) // frame_len
    zcrs: list[float] = []

    for i in range(num_frames):
        frame = samples[i * frame_len : (i + 1) * frame_len]
        # Zero-crossings: sign changes between adjacent samples
        sign_changes = np.sum(frame[:-1] * frame[1:] < 0)
        zcrs.append(float(sign_changes) / float(frame_len - 1))

    if len(zcrs) < 2:
        return 0.0

    return float(round(float(np.var(zcrs)), 6))


def parse_youtube_heatmap(
    info_dict: dict[str, Any],
) -> tuple[tuple[float, float, float], ...]:
    """Safely extract YouTube viewer retention heatmap as (start_sec, end_sec, value) tuples."""
    if not isinstance(info_dict, dict):
        return ()

    raw_heatmap = info_dict.get("heatmap")
    if not isinstance(raw_heatmap, (list, tuple)):
        return ()

    results: list[tuple[float, float, float]] = []
    for item in raw_heatmap:
        if not isinstance(item, dict):
            continue
        try:
            start_t = float(item.get("start_time", 0.0))
            end_t = float(item.get("end_time", 0.0))
            val = float(item.get("value", 0.0))
            results.append((round(start_t, 3), round(end_t, 3), round(val, 4)))
        except (ValueError, TypeError):
            continue

    return tuple(results)


# =====================================================================
# VideoSignalExtractor Class
# =====================================================================


class VideoSignalExtractor:
    """CPU-only audio and visual signal extraction engine."""

    def __init__(
        self,
        subprocess_runner: (
            Callable[[list[str]], subprocess.CompletedProcess[Any]] | None
        ) = None,
        ffmpeg_bin: str | None = None,
    ) -> None:
        self._runner = subprocess_runner
        self._ffmpeg_bin = ffmpeg_bin or shutil.which("ffmpeg") or "ffmpeg"

    def _execute(self, cmd: list[str]) -> subprocess.CompletedProcess[Any]:
        if self._runner is not None:
            return self._runner(cmd)
        return subprocess.run(cmd, capture_output=True, text=True, check=True)

    def extract_wav_slice(
        self,
        video_path: Path,
        start_second: float,
        end_second: float,
        wav_out: Path,
    ) -> None:
        """Extract a 16 kHz mono PCM WAV slice for a batch window."""
        wav_out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            self._ffmpeg_bin,
            "-y",
            "-ss",
            f"{start_second:.3f}",
            "-to",
            f"{end_second:.3f}",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            str(wav_out),
        ]
        self._execute(cmd)

    def extract_batch_signals(
        self,
        video_path: Path,
        wav_path: Path,
        batch_id: str,
        start_second: float,
        end_second: float,
    ) -> BatchRawSignalsContract:
        """Run FFmpeg audio silencedetect/astats and visual scene cut detection on a batch window."""
        # 1. Audio DSP: silencedetect and astats RMS on the 16 kHz mono WAV slice
        audio_cmd = [
            self._ffmpeg_bin,
            "-i",
            str(wav_path),
            "-af",
            "silencedetect=noise=-35dB:d=0.35,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level",
            "-f",
            "null",
            "-",
        ]
        try:
            res_audio = self._execute(audio_cmd)
            combined_audio_text = (
                (getattr(res_audio, "stderr", "") or "")
                + "\n"
                + (getattr(res_audio, "stdout", "") or "")
            )
            silence_intervals = parse_silencedetect_output(
                combined_audio_text, offset_second=start_second
            )
            rms_frames = parse_astats_rms_output(
                combined_audio_text, offset_second=start_second
            )
        except Exception:
            silence_intervals = ()
            rms_frames = ()

        # 2. Audio ZCR variance on the 16 kHz mono WAV slice
        zcr_variance = compute_pcm_zcr_variance(wav_path, frame_seconds=1.0)

        # 3. Visual proxy pass: downscaled 320x180 at 2fps detecting scene transitions > 0.3
        visual_cmd = [
            self._ffmpeg_bin,
            "-ss",
            f"{start_second:.3f}",
            "-to",
            f"{end_second:.3f}",
            "-i",
            str(video_path),
            "-vf",
            "scale=320:180,fps=2,select='gt(scene,0.3)',showinfo",
            "-f",
            "null",
            "-",
        ]
        try:
            res_visual = self._execute(visual_cmd)
            combined_visual_text = (
                (getattr(res_visual, "stderr", "") or "")
                + "\n"
                + (getattr(res_visual, "stdout", "") or "")
            )
            scene_cut_timestamps = parse_scene_timestamps_output(
                combined_visual_text, offset_second=start_second
            )
        except Exception:
            scene_cut_timestamps = ()

        return BatchRawSignalsContract(
            batch_id=batch_id,
            rms_frames=rms_frames,
            silence_intervals=silence_intervals,
            zcr_variance=zcr_variance,
            scene_cut_timestamps=scene_cut_timestamps,
        )
