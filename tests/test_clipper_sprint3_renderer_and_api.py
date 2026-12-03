"""Unit tests for Sprint 3: Local FFmpeg Renderer & FastAPI Clipper Endpoints.

100% offline, zero network dependencies, executing with high signal and fast performance.
"""

import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from content_creation.api.app import app
from content_creation.api.routes.clipper import (
    CLIPPER_JOBS,
    get_intake_service,
    get_renderer,
    get_scoring_pipeline,
)
from content_creation.clipper import (
    ClipScoringPipeline,
    LocalFFmpegRenderer,
    MediaIntakeService,
    RenderArtifact,
    RenderError,
    ScoredClipResult,
    escape_ffmpeg_filter_path,
    generate_ass_subtitles,
)
from content_creation.clipper.renderer import build_ffmpeg_filtergraph
from content_creation.contracts.agency import StrategistCritiqueContract
from content_creation.contracts.clipper import (
    CandidateWindowContract,
    ClipCutRangeContract,
    ClipEDLContract,
    TranscriptSegmentContract,
    VideoSourceContract,
)


def _build_test_edl_multi_cut() -> ClipEDLContract:
    """Build a multi-cut EDL with a removed gap in the middle."""
    # Cut 1: 10.0s -> 22.0s (12.0s duration)
    # Gap removed: 22.0s -> 45.0s
    # Cut 2: 45.0s -> 61.0s (16.0s duration)
    # Total duration = 28.0s
    cut1 = ClipCutRangeContract(
        start_second=10.0,
        end_second=22.0,
        spoken_text="Attention mechanisms allow transformers to dynamically route information.",
        overlay_text="Dynamic Routing",
    )
    cut2 = ClipCutRangeContract(
        start_second=45.0,
        end_second=61.0,
        spoken_text="This eliminates the recurrent bottleneck and scales training across GPUs.",
        overlay_text="Scale Compute",
    )
    return ClipEDLContract(
        clip_id="clip_test_001",
        job_id="job_test_001",
        title="Transformer Scaling Laws",
        layout_preset="center_9_16",
        facecam_corner="top_right",
        cuts=(cut1, cut2),
        total_duration_seconds=28.0,
        publish_confidence=0.88,
        hook_reason="Contrarian architecture breakdown",
    )


def _build_test_video_source() -> VideoSourceContract:
    """Build a test VideoSourceContract matching the test EDL."""
    segments = (
        TranscriptSegmentContract(
            segment_index=0,
            start_second=10.0,
            end_second=22.0,
            text="Attention mechanisms allow transformers to dynamically route information.",
        ),
        TranscriptSegmentContract(
            segment_index=1,
            start_second=22.0,
            end_second=45.0,
            text="This middle segment is boring filler that we cut out completely.",
        ),
        TranscriptSegmentContract(
            segment_index=2,
            start_second=45.0,
            end_second=61.0,
            text="This eliminates the recurrent bottleneck and scales training across GPUs.",
        ),
    )
    return VideoSourceContract(
        job_id="job_test_001",
        source_url="https://www.youtube.com/watch?v=0123456789A",
        local_video_path="/mock/source.mp4",
        title="Transformer Scaling Laws",
        duration_seconds=61.0,
        transcript_source="youtube_manual",
        segments=segments,
    )


# =====================================================================
# 1. ASS Subtitle Remapping & Windows Path Escaping Tests
# =====================================================================


class TestAssSubtitleRemappingAndEscaping:
    """Verify continuous timestamp remapping across cuts and FFmpeg filter path escaping."""

    def test_windows_filter_path_escaping(self) -> None:
        raw_path = Path(r"C:\Users\Aryan\clips\clip_1.ass")
        escaped = escape_ffmpeg_filter_path(raw_path)
        assert escaped == "C\\:/Users/Aryan/clips/clip_1.ass"

    def test_ass_subtitle_generation_remaps_continuous_timeline(
        self, tmp_path: Path
    ) -> None:
        edl = _build_test_edl_multi_cut()
        out_ass = tmp_path / "subtitles.ass"
        generate_ass_subtitles(edl, out_ass)

        assert out_ass.exists()
        content = out_ass.read_text(encoding="utf-8")

        # Verify ASS headers
        assert "[Script Info]" in content
        assert "PlayResX: 1080" in content
        assert "PlayResY: 1920" in content
        assert "[Events]" in content

        # Check Dialogue lines
        dialogue_lines = [
            line for line in content.splitlines() if line.startswith("Dialogue:")
        ]
        assert len(dialogue_lines) >= 2

        # First dialogue event must start at 0:00:00.00
        assert dialogue_lines[0].startswith("Dialogue: 0,0:00:00.00,")

        # The second cut started at 45.0s in source, but in output timeline it must start at 12.0s
        # (the duration of Cut 1), formatted as 0:00:12.00
        has_cut2_start = any(",0:00:12.00," in line for line in dialogue_lines)
        assert (
            has_cut2_start
        ), "Cut 2 must be remapped to start at 0:00:12.00 after Cut 1"


# =====================================================================
# 2. FFmpeg Filtergraph Generation Tests
# =====================================================================


class TestFFmpegFiltergraphGeneration:
    """Verify filtergraph expressions for multi-cut concat, 9:16 presets, and subtitle burn-in."""

    def test_filtergraph_multi_cut_concat(self) -> None:
        edl = _build_test_edl_multi_cut()
        fg = build_ffmpeg_filtergraph(
            edl=edl,
            layout_preset="center_9_16",
            facecam_corner="top_right",
            subtitle_path=None,
            burn_captions=False,
        )

        assert "[0:v]trim=start=10.000:end=22.000" in fg
        assert "[0:v]trim=start=45.000:end=61.000" in fg
        assert "concat=n=2:v=1:a=1[vcat][acat]" in fg
        assert "crop=ih*(9/16):ih:(iw-ih*(9/16))/2:0,scale=1080:1920" in fg

    def test_filtergraph_split_30_70_gaming_corners(self) -> None:
        edl = _build_test_edl_multi_cut()
        corners = ["top_left", "top_right", "bottom_left", "bottom_right"]
        corner_expressions = {}

        for corner in corners:
            fg = build_ffmpeg_filtergraph(
                edl=edl,
                layout_preset="split_30_70_gaming",
                facecam_corner=corner,  # type: ignore[arg-type]
                subtitle_path=None,
                burn_captions=False,
            )
            assert "vstack=inputs=2" in fg
            assert "scale=1080:576[vface]" in fg
            assert "scale=1080:1344[vgame]" in fg
            corner_expressions[corner] = fg

        # Verify all 4 corner crop expressions are distinct
        distinct_fgs = set(corner_expressions.values())
        assert len(distinct_fgs) == 4

    def test_filtergraph_smoothed_speaker_lock(self) -> None:
        edl = _build_test_edl_multi_cut()
        fg = build_ffmpeg_filtergraph(
            edl=edl,
            layout_preset="smoothed_speaker_lock",
            facecam_corner="top_right",
            subtitle_path=None,
            burn_captions=False,
        )
        assert "boxblur=20:5" in fg
        assert "overlay=(W-w)/2:(H-h)/2" in fg

    def test_filtergraph_ass_burn_in(self) -> None:
        edl = _build_test_edl_multi_cut()
        sub_path = Path("/mock/subs/clip.ass")
        fg = build_ffmpeg_filtergraph(
            edl=edl,
            layout_preset="center_9_16",
            facecam_corner="top_right",
            subtitle_path=sub_path,
            burn_captions=True,
        )
        assert "ass=" in fg
        assert "[vout]" in fg


# =====================================================================
# 3. Render Failure Handling Tests
# =====================================================================


class TestRenderFailureHandling:
    """Verify missing ffmpeg binary and command errors raise typed RenderError cleanly."""

    def test_missing_ffmpeg_binary_raises_render_error(self, tmp_path: Path) -> None:
        edl = _build_test_edl_multi_cut()
        src_video = tmp_path / "mock.mp4"
        src_video.write_bytes(b"mock video")

        renderer = LocalFFmpegRenderer(ffmpeg_bin="nonexistent_ffmpeg_bin_12345")
        with patch("shutil.which", return_value=None):
            # Pass nonexistent binary that fails execution
            def failing_runner(cmd: list[str]) -> Any:
                raise FileNotFoundError(
                    "No such file or directory: nonexistent_ffmpeg_bin_12345"
                )

            renderer._runner = failing_runner
            with pytest.raises(RenderError, match="FFmpeg execution failed"):
                renderer.render_clip(edl, src_video, tmp_path)

    def test_ffmpeg_nonzero_exit_code_raises_render_error(self, tmp_path: Path) -> None:
        edl = _build_test_edl_multi_cut()
        src_video = tmp_path / "mock.mp4"
        src_video.write_bytes(b"mock video")

        def error_runner(cmd: list[str]) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(
                args=cmd,
                returncode=1,
                stdout="",
                stderr="Invalid filtergraph syntax: Error parsing filter complex",
            )

        renderer = LocalFFmpegRenderer(
            ffmpeg_bin="ffmpeg", subprocess_runner=error_runner
        )
        with pytest.raises(RenderError, match="FFmpeg process failed"):
            renderer.render_clip(edl, src_video, tmp_path)


# =====================================================================
# 4. FastAPI Clipper Lifecycle Tests
# =====================================================================


class TestFastAPIClipperLifecycle:
    """Verify end-to-end FastAPI clipper lifecycle."""

    @pytest.fixture(autouse=True)
    def clean_job_registry(self) -> None:
        CLIPPER_JOBS.clear()

    def test_fastapi_clipper_full_lifecycle(self, tmp_path: Path) -> None:
        # 1. Setup mock services
        mock_source = _build_test_video_source()
        mock_edl = _build_test_edl_multi_cut()
        mock_critique = StrategistCritiqueContract.from_scores(
            hook_tension_score=8.5,
            info_density_score=8.0,
            value_delta_score=7.8,
            technical_precision_score=8.2,
        )
        mock_window = CandidateWindowContract(
            window_id="win_0001",
            start_second=10.0,
            end_second=61.0,
            transcript_text="Attention mechanisms and scaling compute.",
            segment_indices=(0, 2),
            word_count=50,
            words_per_second=2.2,
        )
        mock_clip_result = ScoredClipResult(
            edl=mock_edl,
            critique=mock_critique,
            window=mock_window,
            used_fallback=True,
        )

        class MockIntakeService:
            def ingest_youtube_url(
                self, url: str, workspace_dir: Path
            ) -> VideoSourceContract:
                return mock_source

            def ingest_local_video(
                self, video_path: Path, subtitle_path: Any, workspace_dir: Path
            ) -> VideoSourceContract:
                return mock_source

        class MockScoringPipeline:
            def generate_ranked_clips(
                self, source: Any, **kwargs: Any
            ) -> list[ScoredClipResult]:
                return [mock_clip_result]

        class MockRenderer:
            def render_clip(
                self,
                edl: Any,
                source_video_path: Any,
                workspace_dir: Any,
                **kwargs: Any,
            ) -> RenderArtifact:
                out_mp4 = tmp_path / f"{edl.clip_id}.mp4"
                out_mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42mock")
                return RenderArtifact(
                    clip_id=edl.clip_id,
                    output_path=out_mp4,
                    subtitle_path=None,
                    duration_seconds=edl.total_duration_seconds,
                    layout_preset=edl.layout_preset,
                    command=["mock_ffmpeg"],
                )

        app.dependency_overrides[get_intake_service] = lambda: MockIntakeService()
        app.dependency_overrides[get_scoring_pipeline] = lambda: MockScoringPipeline()
        app.dependency_overrides[get_renderer] = lambda: MockRenderer()

        client = TestClient(app)

        try:
            # A. Test validation failure on empty source (HTTP 422)
            resp_422 = client.post("/clipper/jobs", json={})
            assert resp_422.status_code == 422

            # B. POST /clipper/jobs (HTTP 201)
            create_resp = client.post(
                "/clipper/jobs",
                json={
                    "youtube_url": "https://www.youtube.com/watch?v=0123456789A",
                    "layout_preset": "center_9_16",
                    "top_k": 3,
                },
            )
            assert create_resp.status_code == 201
            job_data = create_resp.json()
            job_id = job_data["job_id"]
            assert job_id == "job_test_001"
            assert len(job_data["clips"]) == 1
            clip_id = job_data["clips"][0]["clip_id"]
            assert clip_id == "clip_test_001"
            assert job_data["clips"][0]["render_status"] == "not_rendered"

            # C. GET /clipper/jobs/{job_id} (HTTP 200)
            get_resp = client.get(f"/clipper/jobs/{job_id}")
            assert get_resp.status_code == 200
            assert get_resp.json()["job_id"] == job_id

            # D. GET unknown job returns 404
            assert client.get("/clipper/jobs/nonexistent_job").status_code == 404

            # E. GET /download?format=edl_json works before render
            edl_json_resp = client.get(
                f"/clipper/jobs/{job_id}/clips/{clip_id}/download?format=edl_json"
            )
            assert edl_json_resp.status_code == 200
            assert "edl" in edl_json_resp.json()
            assert edl_json_resp.json()["edl"]["clip_id"] == clip_id

            # F. GET /download?format=mp4 returns 404 before render
            mp4_pre_resp = client.get(
                f"/clipper/jobs/{job_id}/clips/{clip_id}/download?format=mp4"
            )
            assert mp4_pre_resp.status_code == 404

            # G. POST /clipper/jobs/{job_id}/clips/{clip_id}/render (HTTP 200)
            render_resp = client.post(
                f"/clipper/jobs/{job_id}/clips/{clip_id}/render",
                json={"layout_preset": "center_9_16", "burn_captions": True},
            )
            assert render_resp.status_code == 200
            assert render_resp.json()["status"] == "rendered"
            assert (
                render_resp.json()["download_url"]
                == f"/clipper/jobs/{job_id}/clips/{clip_id}/download?format=mp4"
            )

            # H. GET /download?format=mp4 succeeds after render
            mp4_post_resp = client.get(
                f"/clipper/jobs/{job_id}/clips/{clip_id}/download?format=mp4"
            )
            assert mp4_post_resp.status_code == 200
            assert mp4_post_resp.headers["content-type"] == "video/mp4"

        finally:
            app.dependency_overrides.clear()
