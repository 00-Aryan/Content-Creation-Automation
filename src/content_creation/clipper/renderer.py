"""Local FFmpeg Renderer for Short-Form Video Clips (Lane 0 / Renderer).

Handles ASS subtitle generation with timestamp remapping across multi-cut EDLs,
Windows filter-path escaping, and FFmpeg filtergraph construction for 9:16 layouts.
"""

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

from content_creation.contracts.clipper import (
    ClipCutRangeContract,
    ClipEDLContract,
    ClipLayoutPreset,
    FacecamCorner,
)


class RenderError(Exception):
    """Raised when video rendering or subtitle generation fails."""

    pass


def escape_ffmpeg_filter_path(path: Path | str) -> str:
    """Escape a filesystem path for use inside FFmpeg filtergraph parameters on Windows and POSIX.

    On Windows, colons ':' must be escaped as '\\:' and backslashes '\\' converted to '/'.
    For example: 'C:\\Users\\Aryan\\clip.ass' -> 'C\\:/Users/Aryan/clip.ass'
    """
    p_str = str(path).replace("\\", "/")
    # Escape colons (e.g. drive letter 'C:')
    p_str = p_str.replace(":", r"\:")
    return p_str


def _format_ass_timestamp(seconds: float) -> str:
    """Format total seconds into ASS timestamp string: H:MM:SS.cs (centiseconds)."""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def generate_ass_subtitles(edl: ClipEDLContract, output_path: Path) -> Path:
    """Generate an Advanced SubStation Alpha (.ass) subtitle file from a ClipEDLContract.

    Crucial feature: Remaps multi-cut timestamps continuously starting from 0:00:00.00,
    removing gaps between cuts, and chunking lines into high-retention 3-5 word phrases.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,65,&H0000FFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3.5,1.5,2,40,40,240,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []
    t_out = 0.0

    for cut in edl.cuts:
        cut_duration = cut.end_second - cut.start_second
        words = cut.spoken_text.strip().split()
        if not words:
            t_out += cut_duration
            continue

        # Chunk words into 3-5 word groups
        chunks: list[list[str]] = []
        i = 0
        n_words = len(words)
        while i < n_words:
            # Pick chunk size 4 (or remaining if <= 5)
            rem = n_words - i
            if rem <= 5:
                chunks.append(words[i:])
                break
            chunks.append(words[i : i + 4])
            i += 4

        # Distribute cut duration proportionally by word count
        words_per_sec = n_words / max(cut_duration, 0.001)
        cur_offset = 0.0

        for ch in chunks:
            ch_word_count = len(ch)
            ch_dur = ch_word_count / words_per_sec
            start_ts = _format_ass_timestamp(t_out + cur_offset)
            end_ts = _format_ass_timestamp(t_out + cur_offset + ch_dur)
            ch_text = " ".join(ch)
            events.append(f"Dialogue: 0,{start_ts},{end_ts},Default,,0,0,0,,{ch_text}")
            cur_offset += ch_dur

        t_out += cut_duration

    content = header + "\n".join(events) + "\n"
    output_path.write_text(content, encoding="utf-8")
    return output_path


def build_ffmpeg_filtergraph(
    edl: ClipEDLContract,
    layout_preset: ClipLayoutPreset,
    facecam_corner: FacecamCorner,
    subtitle_path: Path | None = None,
    burn_captions: bool = True,
) -> str:
    """Build the FFmpeg complex filtergraph expression for cuts, 9:16 layout, and subtitles."""
    filter_parts: list[str] = []
    num_cuts = len(edl.cuts)

    # 1. Multi-cut trimming
    for idx, cut in enumerate(edl.cuts):
        filter_parts.append(
            f"[0:v]trim=start={cut.start_second:.3f}:end={cut.end_second:.3f},"
            f"setpts=PTS-STARTPTS[v{idx}]"
        )
        filter_parts.append(
            f"[0:a]atrim=start={cut.start_second:.3f}:end={cut.end_second:.3f},"
            f"asetpts=PTS-STARTPTS[a{idx}]"
        )

    # 2. Concat cuts
    v_in = "".join(f"[v{i}]" for i in range(num_cuts))
    a_in = "".join(f"[a{i}]" for i in range(num_cuts))
    filter_parts.append(f"{v_in}{a_in}concat=n={num_cuts}:v=1:a=1[vcat][acat]")

    # 3. 9:16 Layout Preset Transformation
    if layout_preset == "center_9_16":
        # Crop center 9:16 and scale to 1080x1920
        filter_parts.append(
            "[vcat]crop=ih*(9/16):ih:(iw-ih*(9/16))/2:0,scale=1080:1920[vlayout]"
        )

    elif layout_preset == "split_30_70_gaming":
        # Top 30%: 1080x576 (facecam)
        # Bottom 70%: 1080x1344 (gameplay)
        # Distinct corner crop expressions for all 4 corners:
        corner_crops = {
            "top_left": "crop=iw/3:ih/3:0:0",
            "top_right": "crop=iw/3:ih/3:iw-iw/3:0",
            "bottom_left": "crop=iw/3:ih/3:0:ih-ih/3",
            "bottom_right": "crop=iw/3:ih/3:iw-iw/3:ih-ih/3",
        }
        face_crop = corner_crops.get(facecam_corner, corner_crops["top_right"])

        filter_parts.append("[vcat]split=2[vsplit1][vsplit2]")
        filter_parts.append(f"[vsplit1]{face_crop},scale=1080:576[vface]")
        filter_parts.append(
            "[vsplit2]crop=ih*(9/16):ih:(iw-ih*(9/16))/2:0,scale=1080:1344[vgame]"
        )
        filter_parts.append("[vface][vgame]vstack=inputs=2[vlayout]")

    elif layout_preset == "smoothed_speaker_lock":
        # Blurred background + centered focused foreground
        filter_parts.append("[vcat]split=2[vbg][vfg]")
        filter_parts.append(
            "[vbg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:5[bg]"
        )
        filter_parts.append(
            "[vfg]scale=1080:1920:force_original_aspect_ratio=decrease[fg]"
        )
        filter_parts.append("[bg][fg]overlay=(W-w)/2:(H-h)/2[vlayout]")

    else:
        # Fallback to center 9:16
        filter_parts.append(
            "[vcat]crop=ih*(9/16):ih:(iw-ih*(9/16))/2:0,scale=1080:1920[vlayout]"
        )

    # 4. Optional Subtitle Burn-In
    if burn_captions and subtitle_path is not None:
        escaped_ass = escape_ffmpeg_filter_path(subtitle_path)
        filter_parts.append(f"[vlayout]ass='{escaped_ass}'[vout]")
    else:
        filter_parts.append("[vlayout]null[vout]")

    return "; ".join(filter_parts)


@dataclass(frozen=True)
class RenderArtifact:
    """Metadata and paths of a completed clip render."""

    clip_id: str
    output_path: Path
    subtitle_path: Path | None
    duration_seconds: float
    layout_preset: ClipLayoutPreset
    command: list[str]


class LocalFFmpegRenderer:
    """Renders ClipEDLContract to MP4 using FFmpeg with layout transformation and ASS subtitles."""

    def __init__(
        self,
        ffmpeg_bin: str | None = None,
        subprocess_runner: (
            Callable[[list[str]], subprocess.CompletedProcess[Any]] | None
        ) = None,
    ) -> None:
        self._ffmpeg_bin = ffmpeg_bin
        self._runner = subprocess_runner

    def _resolve_ffmpeg(self) -> str:
        """Resolve FFmpeg binary path or raise RenderError."""
        if self._ffmpeg_bin:
            return self._ffmpeg_bin
        resolved = shutil.which("ffmpeg")
        if resolved:
            return resolved
        raise RenderError(
            "FFmpeg binary not found on system PATH. Install ffmpeg to enable rendering."
        )

    def render_clip(
        self,
        edl: ClipEDLContract,
        source_video_path: Path,
        workspace_dir: Path,
        layout_preset: ClipLayoutPreset | None = None,
        facecam_corner: FacecamCorner | None = None,
        burn_captions: bool = True,
    ) -> RenderArtifact:
        """Render a clip EDL to MP4 using local FFmpeg."""
        ffmpeg_cmd = self._resolve_ffmpeg()

        if not source_video_path.exists():
            raise RenderError(f"Source video file not found: {source_video_path}")

        layout = layout_preset or edl.layout_preset
        corner = facecam_corner or edl.facecam_corner

        out_dir = workspace_dir / edl.clip_id
        out_dir.mkdir(parents=True, exist_ok=True)
        out_mp4 = out_dir / f"{edl.clip_id}.mp4"

        # Generate ASS subtitle file if requested
        sub_path: Path | None = None
        if burn_captions:
            sub_file = out_dir / f"{edl.clip_id}.ass"
            sub_path = generate_ass_subtitles(edl, sub_file)

        filter_complex = build_ffmpeg_filtergraph(
            edl=edl,
            layout_preset=layout,
            facecam_corner=corner,
            subtitle_path=sub_path,
            burn_captions=burn_captions,
        )

        cmd = [
            ffmpeg_cmd,
            "-y",
            "-i",
            str(source_video_path),
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "[acat]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]

        runner = self._runner or (
            lambda c: subprocess.run(c, capture_output=True, text=True, check=True)
        )

        try:
            res = runner(cmd)
            if hasattr(res, "returncode") and res.returncode != 0:
                err_text = getattr(res, "stderr", "") or f"exit code {res.returncode}"
                raise RenderError(f"FFmpeg process failed: {err_text}")
        except Exception as e:
            if isinstance(e, RenderError):
                raise
            raise RenderError(f"FFmpeg execution failed: {e}") from e

        return RenderArtifact(
            clip_id=edl.clip_id,
            output_path=out_mp4,
            subtitle_path=sub_path,
            duration_seconds=edl.total_duration_seconds,
            layout_preset=layout,
            command=cmd,
        )
