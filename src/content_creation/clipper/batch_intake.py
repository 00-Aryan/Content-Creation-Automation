"""Native LangGraph 5-Minute Batch Workflow for Video RAG Foundation.

Orchestrates sequential, CPU-safe batch ingestion of long-form VODs using
LangGraph Functional API (@entrypoint, @task, SqliteSaver, RetryPolicy, get_stream_writer).
Persists durable checkpoints to SQLite so interrupted runs can resume seamlessly
without re-executing Whisper or FFmpeg DSP.
"""

import sqlite3
from pathlib import Path
from typing import Any, Callable, Sequence

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.config import get_stream_writer
from langgraph.func import entrypoint, task
from langgraph.types import RetryPolicy

from content_creation.clipper.signals import VideoSignalExtractor
from content_creation.contracts.clipper import TranscriptSegmentContract
from content_creation.contracts.video_rag import (
    BatchCheckpointContract,
    BatchOutputContract,
)


def compute_batch_windows(
    duration_seconds: float,
    batch_seconds: float = 300.0,
    overlap_seconds: float = 15.0,
) -> list[tuple[int, float, float]]:
    """Compute overlapping batch windows across total VOD duration.

    Example: 720s with batch=300s, overlap=15s yields:
    (0, 0.0, 300.0), (1, 285.0, 585.0), (2, 570.0, 720.0).
    """
    if duration_seconds <= 0.0:
        return []

    windows: list[tuple[int, float, float]] = []
    step = max(1.0, batch_seconds - overlap_seconds)
    current_start = 0.0
    idx = 0

    while current_start < duration_seconds:
        current_end = min(current_start + batch_seconds, duration_seconds)
        windows.append((idx, round(current_start, 3), round(current_end, 3)))
        if current_end >= duration_seconds:
            break
        current_start += step
        idx += 1

    return windows


def create_sqlite_checkpointer(db_path: Path) -> tuple[sqlite3.Connection, SqliteSaver]:
    """Create a WAL-mode SQLite connection and initialize a LangGraph SqliteSaver checkpointer."""
    db_file = Path(db_path)
    db_file.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_file), check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=5000;")

    checkpointer = SqliteSaver(conn)
    checkpointer.setup()
    return conn, checkpointer


class BatchIntakeWorkflow:
    """Sequential CPU-friendly batch intake workflow leveraging LangGraph functional tasks."""

    def __init__(
        self,
        checkpointer: SqliteSaver,
        signal_extractor: VideoSignalExtractor | None = None,
        transcriber: (
            Callable[[Path], Sequence[TranscriptSegmentContract]] | None
        ) = None,
        batch_seconds: float = 300.0,
        overlap_seconds: float = 15.0,
    ) -> None:
        self.checkpointer = checkpointer
        self.signal_extractor = signal_extractor or VideoSignalExtractor()
        self.transcriber = transcriber
        self.batch_seconds = batch_seconds
        self.overlap_seconds = overlap_seconds

        self._build_workflow()

    def _build_workflow(self) -> None:
        """Construct the LangGraph @task and @entrypoint functions bound to this workflow instance."""

        @task(retry_policy=RetryPolicy(max_attempts=2))  # type: ignore[arg-type]
        def process_vod_batch_task(batch_spec: dict[str, Any]) -> dict[str, Any]:
            video_id = str(batch_spec["video_id"])
            video_path = Path(batch_spec["video_path"])
            batch_index = int(batch_spec["batch_index"])
            start_second = float(batch_spec["start_second"])
            end_second = float(batch_spec["end_second"])
            overlap_seconds = float(batch_spec.get("overlap_seconds", 15.0))
            workspace_dir = Path(batch_spec["workspace_dir"])

            batch_id = f"{video_id}:b{batch_index:03d}"
            tmp_dir = workspace_dir / video_id / "tmp"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            wav_slice = tmp_dir / f"slice_{video_id}_b{batch_index:03d}.wav"

            try:
                # 1. Extract 16 kHz mono WAV slice
                self.signal_extractor.extract_wav_slice(
                    video_path, start_second, end_second, wav_slice
                )

                # 2. Obtain batch segments (slicing existing or transcribing slice)
                batch_segments: list[TranscriptSegmentContract] = []
                raw_segments = batch_spec.get("segments") or []

                if raw_segments:
                    batch_segments = [
                        TranscriptSegmentContract.model_validate(s)
                        for s in raw_segments
                    ]
                elif self.transcriber is not None:
                    transcribed = self.transcriber(wav_slice)
                    for i, s in enumerate(transcribed):
                        shifted_start = round(s.start_second + start_second, 3)
                        shifted_end = round(s.end_second + start_second, 3)
                        if shifted_end <= shifted_start:
                            shifted_end = round(shifted_start + 0.1, 3)
                        batch_segments.append(
                            TranscriptSegmentContract(
                                segment_index=i,
                                start_second=shifted_start,
                                end_second=shifted_end,
                                text=s.text,
                            )
                        )

                # 3. Extract audio and visual DSP signals
                signals = self.signal_extractor.extract_batch_signals(
                    video_path, wav_slice, batch_id, start_second, end_second
                )

                # 4. Formulate completed checkpoint and output
                checkpoint = BatchCheckpointContract(
                    batch_id=batch_id,
                    video_id=video_id,
                    batch_index=batch_index,
                    start_second=start_second,
                    end_second=end_second,
                    overlap_seconds=overlap_seconds,
                    status="completed",
                    segment_count=len(batch_segments),
                )
                output = BatchOutputContract(
                    checkpoint=checkpoint,
                    segments=tuple(batch_segments),
                    signals=signals,
                )
                return output.model_dump(mode="json")

            finally:
                if wav_slice.exists():
                    try:
                        wav_slice.unlink()
                    except OSError:
                        pass

        @entrypoint(checkpointer=self.checkpointer)
        def run_batch_intake(
            workflow_input: dict[str, Any] | None,
        ) -> list[dict[str, Any]]:
            if workflow_input is None:
                raise ValueError(
                    "Workflow input is required when not resuming from checkpoint"
                )

            video_id = str(workflow_input["video_id"])
            video_path = str(workflow_input["video_path"])
            duration_seconds = float(workflow_input["duration_seconds"])
            workspace_dir = str(workflow_input["workspace_dir"])
            batch_seconds = float(
                workflow_input.get("batch_seconds", self.batch_seconds)
            )
            overlap_seconds = float(
                workflow_input.get("overlap_seconds", self.overlap_seconds)
            )
            existing_segments = workflow_input.get("existing_segments") or []

            writer = get_stream_writer()
            windows = compute_batch_windows(
                duration_seconds, batch_seconds, overlap_seconds
            )
            total = len(windows)
            batch_results: list[dict[str, Any]] = []

            for idx, start_sec, end_sec in windows:
                # Slices existing segments overlapping this window
                window_segments = [
                    s
                    for s in existing_segments
                    if s.get("end_second", 0.0) > start_sec
                    and s.get("start_second", 0.0) < end_sec
                ]
                batch_spec: dict[str, Any] = {
                    "video_id": video_id,
                    "video_path": video_path,
                    "batch_index": idx,
                    "start_second": start_sec,
                    "end_second": end_sec,
                    "overlap_seconds": overlap_seconds,
                    "workspace_dir": workspace_dir,
                    "segments": window_segments,
                }
                res: Any = process_vod_batch_task(batch_spec).result()  # type: ignore[arg-type]

                if writer is not None:
                    writer(
                        {
                            "event": "batch_completed",
                            "video_id": video_id,
                            "batch_index": idx,
                            "completed_batches": idx + 1,
                            "total_batches": total,
                        }
                    )

                batch_results.append(res)

            return batch_results

        self._task_fn: Any = process_vod_batch_task
        self.workflow = run_batch_intake

    def run_or_resume(
        self,
        video_id: str,
        video_path: Path,
        duration_seconds: float,
        workspace_dir: Path,
        existing_segments: tuple[TranscriptSegmentContract, ...] = (),
        resume: bool = False,
        progress_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> list[BatchOutputContract]:
        """Run batch intake from scratch or resume from a durable checkpoint on failure."""
        thread_id = f"clipper:{video_id}"
        config = {"configurable": {"thread_id": thread_id}}

        checkpoint_tuple = self.checkpointer.get_tuple(config)  # type: ignore[arg-type]
        has_pending = checkpoint_tuple is not None and bool(
            checkpoint_tuple.pending_writes
        )

        if has_pending or (checkpoint_tuple is not None and resume):
            input_payload = None
        else:
            input_payload = {
                "video_id": video_id,
                "video_path": str(video_path.resolve()),
                "duration_seconds": duration_seconds,
                "workspace_dir": str(workspace_dir.resolve()),
                "existing_segments": [
                    s.model_dump(mode="json") for s in existing_segments
                ],
                "batch_seconds": self.batch_seconds,
                "overlap_seconds": self.overlap_seconds,
            }

        if progress_callback is not None:
            final_result = None
            for mode, payload in self.workflow.stream(
                input_payload, config=config, stream_mode=["custom", "values"]  # type: ignore[call-overload]
            ):
                if mode == "custom":
                    progress_callback(payload)
                elif mode == "values":
                    final_result = payload
            raw_outputs = final_result or []
        else:
            raw_outputs = self.workflow.invoke(input_payload, config=config)  # type: ignore[call-overload]

        # Deserialize outputs into list[BatchOutputContract]
        deserialized: list[BatchOutputContract] = []
        if isinstance(raw_outputs, list):
            for item in raw_outputs:
                if isinstance(item, BatchOutputContract):
                    deserialized.append(item)
                elif isinstance(item, dict):
                    deserialized.append(BatchOutputContract.model_validate(item))
        return deserialized
