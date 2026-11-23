"""Unit tests for Sprint 1 (Video RAG Foundation): Lane 0 RAG Contracts, Signals & LangGraph Workflow.

100% offline, zero network dependencies, executing with high signal and fast performance.
Covers:
1. VideoChunkContract & ClipCutRangeContract validation and backwards compatibility.
2. Signal parsers (silence, RMS, scene cuts, heatmap) and real synthesized WAV DSP.
3. 12-minute VOD LangGraph SqliteSaver checkpointing, durable retry, and clean resume.
"""

import math
import struct
import wave
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest
from pydantic import ValidationError

from content_creation.clipper.batch_intake import (
    BatchIntakeWorkflow,
    compute_batch_windows,
    create_sqlite_checkpointer,
)
from content_creation.clipper.signals import (
    VideoSignalExtractor,
    compute_pcm_zcr_variance,
    parse_astats_rms_output,
    parse_scene_timestamps_output,
    parse_silencedetect_output,
    parse_youtube_heatmap,
)
from content_creation.contracts.clipper import (
    ClipCutRangeContract,
    TranscriptSegmentContract,
)
from content_creation.contracts.video_rag import (
    AudioReactionMetrics,
    BatchCheckpointContract,
    BatchOutputContract,
    BatchRawSignalsContract,
    LexicalDiscourseMetrics,
    OverlayGuardrailReport,
    ReactionMetadata,
    RetrievalQueryContract,
    RetrievedArcCandidate,
    VideoChunkContract,
    VisualPacingMetrics,
)


def _make_dummy_reaction() -> ReactionMetadata:
    return ReactionMetadata(
        audio=AudioReactionMetrics(
            rms_db_mean=-22.5,
            rms_db_peak=-12.0,
            rms_zscore=1.45,
            silence_ratio=0.15,
            vocal_energy_variance=0.08,
        ),
        visual=VisualPacingMetrics(
            scene_cut_count=8,
            scene_cuts_per_min=16.0,
            youtube_heatmap_peak=0.85,
            youtube_heatmap_mean=0.62,
        ),
        lexical=LexicalDiscourseMetrics(
            word_count=85,
            words_per_second=2.83,
            wps_zscore=0.92,
            has_question=True,
            has_contrarian_marker=False,
            hook_markers=("watch this",),
            entities=("Transformer", "Attention"),
        ),
        composite_energy_score=0.78,
    )


# =====================================================================
# 1. Contract Validation & Backwards Compatibility Tests
# =====================================================================


class TestVideoRagContracts:
    """Test Lane 0 Video RAG Contract constraints and backwards compatibility."""

    def test_video_chunk_contract_parent_arc_valid(self) -> None:
        reaction = _make_dummy_reaction()
        chunk = VideoChunkContract(
            chunk_id="chunk_arc_001",
            video_id="vod_100",
            chunk_level="parent_arc",
            parent_chunk_id=None,
            start_second=10.0,
            end_second=45.0,
            text="This is an extensive parent narrative arc.",
            segment_indices=(0, 1, 2),
            reaction=reaction,
        )
        assert chunk.chunk_id == "chunk_arc_001"
        assert chunk.chunk_level == "parent_arc"
        assert chunk.parent_chunk_id is None
        assert chunk.track == "general"

    def test_video_chunk_contract_micro_beat_valid(self) -> None:
        reaction = _make_dummy_reaction()
        beat = VideoChunkContract(
            chunk_id="chunk_beat_001",
            video_id="vod_100",
            chunk_level="micro_beat",
            parent_chunk_id="chunk_arc_001",
            start_second=10.0,
            end_second=22.0,
            text="Hook micro beat",
            segment_indices=(0,),
            reaction=reaction,
        )
        assert beat.chunk_level == "micro_beat"
        assert beat.parent_chunk_id == "chunk_arc_001"

    def test_video_chunk_contract_rejects_micro_beat_without_parent_chunk_id(
        self,
    ) -> None:
        reaction = _make_dummy_reaction()
        with pytest.raises(ValidationError, match="parent_chunk_id must be provided"):
            VideoChunkContract(
                chunk_id="chunk_beat_bad",
                video_id="vod_100",
                chunk_level="micro_beat",
                parent_chunk_id=None,
                start_second=0.0,
                end_second=10.0,
                text="Missing parent ID",
                segment_indices=(0,),
                reaction=reaction,
            )

    def test_video_chunk_contract_rejects_end_le_start(self) -> None:
        reaction = _make_dummy_reaction()
        with pytest.raises(
            ValidationError, match="must be strictly greater than start_second"
        ):
            VideoChunkContract(
                chunk_id="chunk_bad_times",
                video_id="vod_100",
                chunk_level="parent_arc",
                start_second=20.0,
                end_second=20.0,
                text="Zero duration chunk",
                segment_indices=(0,),
                reaction=reaction,
            )

    def test_clip_cut_range_contract_backwards_compatible(self) -> None:
        # Existing caller shape (no new fields passed)
        legacy_cut = ClipCutRangeContract(
            start_second=2.0,
            end_second=8.5,
            spoken_text="Attention is all you need.",
            overlay_text="Transformers",
        )
        assert legacy_cut.start_second == 2.0
        assert legacy_cut.end_second == 8.5
        assert legacy_cut.beat_role is None
        assert legacy_cut.pacing_cue == "normal"
        assert legacy_cut.source_clip_ref is None

        # Extended caller shape
        extended_cut = ClipCutRangeContract(
            start_second=12.0,
            end_second=20.0,
            spoken_text="Watch this dynamic scaling.",
            overlay_text="Scaling Laws",
            beat_role="hook",
            pacing_cue="rapid",
            source_clip_ref="beat_001",
        )
        assert extended_cut.beat_role == "hook"
        assert extended_cut.pacing_cue == "rapid"
        assert extended_cut.source_clip_ref == "beat_001"

    def test_retrieval_query_and_guardrail_report_bounds(self) -> None:
        query = RetrievalQueryContract(
            mode="intra_vod_highlights",
            video_id="vod_100",
            min_rms_zscore=1.0,
            max_silence_ratio=0.25,
            min_duration_sec=25.0,
            max_duration_sec=60.0,
            top_k=5,
        )
        assert query.top_k == 5
        assert query.max_silence_ratio == 0.25

        with pytest.raises(
            ValidationError, match="max_duration_sec .* must be greater"
        ):
            RetrievalQueryContract(
                mode="intra_vod_highlights",
                min_duration_sec=40.0,
                max_duration_sec=30.0,
            )

        report = OverlayGuardrailReport(
            numeric_delta_verified=True,
            unverified_numbers=(),
            passed=True,
        )
        assert report.passed is True


# =====================================================================
# 2. Signal Parsers & Real WAV DSP Tests
# =====================================================================


class TestSignalParsersAndDSP:
    """Test pure signal parsers and numpy/wave DSP algorithms."""

    def test_parse_silencedetect_output(self) -> None:
        stderr_sample = """
[silencedetect @ 0x7fa] silence_start: 12.345
[silencedetect @ 0x7fa] silence_end: 15.678 | silence_duration: 3.333
[silencedetect @ 0x7fa] silence_start: 22.0
[silencedetect @ 0x7fa] silence_end: 24.5 | silence_duration: 2.5
"""
        intervals = parse_silencedetect_output(stderr_sample, offset_second=100.0)
        assert len(intervals) == 2
        assert intervals[0] == (112.345, 115.678)
        assert intervals[1] == (122.0, 124.5)

    def test_parse_astats_rms_output_clamps_negative_inf(self) -> None:
        output_sample = """
frame:0 pts:0 pts_time: 1.000000
lavfi.astats.Overall.RMS_level=-24.1200
frame:1 pts:16000 pts_time: 2.000000
lavfi.astats.Overall.RMS_level=-inf
frame:2 pts:32000 pts_time: 3.000000
lavfi.astats.Overall.RMS_level=-18.5000
"""
        frames = parse_astats_rms_output(output_sample, offset_second=50.0)
        assert len(frames) == 3
        assert frames[0] == (51.0, -24.12)
        assert frames[1] == (52.0, -90.0)  # Clamped -inf safely to -90.0
        assert frames[2] == (53.0, -18.5)

    def test_parse_scene_timestamps_output(self) -> None:
        stderr_sample = """
[Parsed_showinfo_2 @ 0x1] n:0 pts:64000 pts_time:4.000000 pos:1024
[Parsed_showinfo_2 @ 0x1] n:1 pts:128000 pts_time:8.000000 pos:2048
[Parsed_showinfo_2 @ 0x1] n:2 pts:128000 pts_time:8.000000 pos:2048
"""
        scenes = parse_scene_timestamps_output(stderr_sample, offset_second=10.0)
        assert scenes == (14.0, 18.0)  # Deduplicated and sorted

    def test_parse_youtube_heatmap(self) -> None:
        info_dict = {
            "heatmap": [
                {"start_time": 0.0, "end_time": 10.0, "value": 0.45},
                {"start_time": 10.0, "end_time": 20.0, "value": 0.88},
            ]
        }
        res = parse_youtube_heatmap(info_dict)
        assert len(res) == 2
        assert res[0] == (0.0, 10.0, 0.45)
        assert res[1] == (10.0, 20.0, 0.88)

        # Empty or invalid heatmap
        assert parse_youtube_heatmap({}) == ()
        assert parse_youtube_heatmap({"heatmap": None}) == ()

    def test_compute_pcm_zcr_variance_on_synthesized_wav(self, tmp_path: Path) -> None:
        wav_path = tmp_path / "synth_30s.wav"
        framerate = 16000
        duration_sec = 30.0
        total_samples = int(framerate * duration_sec)

        # Generate audio with two contrasting frequency sections (producing non-zero ZCR variance)
        # First 15s: 200 Hz sine wave (low ZCR)
        # Last 15s: 3000 Hz sine wave (high ZCR)
        t = np.linspace(0, duration_sec, total_samples, endpoint=False)
        audio = np.zeros(total_samples, dtype=np.float32)
        half = total_samples // 2
        audio[:half] = np.sin(2 * np.pi * 200 * t[:half]) * 16000
        audio[half:] = np.sin(2 * np.pi * 3000 * t[half:]) * 16000
        int16_audio = audio.astype(np.int16)

        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(framerate)
            wf.writeframes(int16_audio.tobytes())

        variance = compute_pcm_zcr_variance(wav_path, frame_seconds=1.0)
        assert variance > 0.0

        # Non-existent or empty WAV returns 0.0
        assert compute_pcm_zcr_variance(tmp_path / "does_not_exist.wav") == 0.0


# =====================================================================
# 3. 12-Minute LangGraph SqliteSaver Checkpointing & Clean Resume
# =====================================================================


class TestLangGraphBatchWorkflowDurability:
    """Test 12-minute VOD processing, SqliteSaver checkpointing, and clean resume."""

    def test_compute_batch_windows_720s(self) -> None:
        windows = compute_batch_windows(
            duration_seconds=720.0, batch_seconds=300.0, overlap_seconds=15.0
        )
        assert windows == [
            (0, 0.0, 300.0),
            (1, 285.0, 585.0),
            (2, 570.0, 720.0),
        ]

    def test_12m_vod_langgraph_sqlite_checkpoint_and_resume(
        self, tmp_path: Path
    ) -> None:
        db_path = tmp_path / "clipper_checkpoints.sqlite"
        conn, checkpointer = create_sqlite_checkpointer(db_path)

        video_path = tmp_path / "vid_12m.mp4"
        video_path.write_bytes(b"mock video data 720s")

        # Track execution call counts per batch
        extractor_call_history: list[str] = []
        transcriber_call_history: list[str] = []

        fail_batch_2 = True

        mock_extractor = MagicMock(spec=VideoSignalExtractor)
        mock_extractor.extract_wav_slice.side_effect = (
            lambda v, s, e, out: out.write_bytes(b"dummy wav slice")
        )

        def mock_extract_batch_signals(video_p, wav_p, batch_id, start_s, end_s):
            extractor_call_history.append(batch_id)
            if batch_id == "vid_12m:b002" and fail_batch_2:
                raise RuntimeError(
                    "DSP failure on Batch 2 (simulate hardware interrupt)"
                )
            return BatchRawSignalsContract(
                batch_id=batch_id,
                rms_frames=((start_s + 1.0, -22.0),),
                silence_intervals=((start_s + 5.0, start_s + 7.0),),
                zcr_variance=0.015,
                scene_cut_timestamps=(start_s + 12.0,),
            )

        mock_extractor.extract_batch_signals.side_effect = mock_extract_batch_signals

        def mock_transcribe(wav_slice: Path) -> tuple[TranscriptSegmentContract, ...]:
            transcriber_call_history.append(wav_slice.name)
            return (
                TranscriptSegmentContract(
                    segment_index=0,
                    start_second=0.5,
                    end_second=4.5,
                    text="Spoken segment in batch",
                ),
            )

        workflow = BatchIntakeWorkflow(
            checkpointer=checkpointer,
            signal_extractor=mock_extractor,
            transcriber=mock_transcribe,
            batch_seconds=300.0,
            overlap_seconds=15.0,
        )

        # -------------------------------------------------------------
        # Pass 1: Deliberate failure on Batch 2
        # -------------------------------------------------------------
        progress_events_run1: list[dict] = []
        with pytest.raises(Exception, match="DSP failure on Batch 2"):
            workflow.run_or_resume(
                video_id="vid_12m",
                video_path=video_path,
                duration_seconds=720.0,
                workspace_dir=tmp_path,
                progress_callback=progress_events_run1.append,
            )

        # Batches 0 and 1 completed and were persisted to SQLite
        b0_count_run1 = extractor_call_history.count("vid_12m:b000")
        b1_count_run1 = extractor_call_history.count("vid_12m:b001")
        assert b0_count_run1 == 1
        assert b1_count_run1 == 1

        # -------------------------------------------------------------
        # Pass 2: Resume on thread_id="clipper:vid_12m" after resolving failure
        # -------------------------------------------------------------
        fail_batch_2 = False
        progress_events_run2: list[dict] = []

        resumed_outputs = workflow.run_or_resume(
            video_id="vid_12m",
            video_path=video_path,
            duration_seconds=720.0,
            workspace_dir=tmp_path,
            resume=True,
            progress_callback=progress_events_run2.append,
        )

        # Verify all 3 batch outputs returned
        assert len(resumed_outputs) == 3
        batch_ids = [out.checkpoint.batch_id for out in resumed_outputs]
        assert batch_ids == ["vid_12m:b000", "vid_12m:b001", "vid_12m:b002"]

        # ZERO re-execution of Batches 0 and 1 from checkpointer!
        assert extractor_call_history.count("vid_12m:b000") == b0_count_run1
        assert extractor_call_history.count("vid_12m:b001") == b1_count_run1
        # Batch 2 completed on resume
        assert "vid_12m:b002" in extractor_call_history

        # Verify progress events emitted
        assert len(progress_events_run2) == 3
        assert [e["completed_batches"] for e in progress_events_run2] == [1, 2, 3]

        conn.close()
