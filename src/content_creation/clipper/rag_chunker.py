"""Parent-Child Topic-Valley Chunker & Reaction Metadata for Video RAG Foundation.

Generates hierarchical video chunks:
- Step A: Child micro-beats (6–12s) bounded by sentence punctuation, silence gaps, and hard ceilings.
- Step B: Parent narrative arcs (30–60s) partitioned at topic-shift valleys combined with silence or punctuation.
- Step C: Multimodal reaction metadata (Audio DSP, Visual Pacing, Lexical Discourse, and Composite Energy).
- Step D: Parent-first contract instantiation producing frozen VideoChunkContract objects.
"""

from dataclasses import dataclass
import math
import re
from typing import Sequence

import numpy as np

from content_creation.clipper.embeddings import (
    EmbeddingProvider,
    HashBagEmbeddingProvider,
    cosine_similarity,
)
from content_creation.clipper.seam_stitcher import StitchedVodData
from content_creation.contracts.clipper import TranscriptSegmentContract
from content_creation.contracts.video_rag import (
    AudioReactionMetrics,
    LexicalDiscourseMetrics,
    RagTrackLabel,
    ReactionMetadata,
    VideoChunkContract,
    VisualPacingMetrics,
)

HOOK_PATTERNS = (
    "watch this",
    "look at this",
    "check this out",
    "here is why",
    "here's why",
    "the secret",
    "did you know",
    "what if",
    "believe it or not",
    "stop doing",
    "pay attention",
    "listen carefully",
    "the truth about",
    "most people don't know",
    "the biggest mistake",
    "you won't believe",
)

CONTRARIAN_TOKENS = {
    "actually",
    "wrong",
    "myth",
    "stop",
    "nobody",
    "never",
    "wait",
    "however",
    "instead",
    "but",
    "false",
    "misconception",
    "untrue",
}

COMMON_TECH_TERMS = (
    "Transformer",
    "Attention",
    "PyTorch",
    "TensorFlow",
    "LLM",
    "GPT",
    "BERT",
    "Diffusion",
    "Backpropagation",
    "Gradient",
    "Neural",
    "CNN",
    "RNN",
    "LSTM",
    "ONNX",
    "Whisper",
    "FFmpeg",
    "ChromaDB",
    "LangGraph",
    "LangChain",
)

STOP_WORDS = {
    "the", "this", "that", "these", "those", "and", "but", "for", "with",
    "they", "what", "when", "where", "which", "who", "why", "how", "here",
    "there", "then", "now", "just", "very", "also", "some", "many", "all",
    "you", "your", "our", "their", "its", "it", "we", "he", "she", "one"
}


@dataclass(frozen=True)
class ChunkingResult:
    """Result of hierarchical chunking containing parent arcs and child micro beats."""

    parent_arcs: tuple[VideoChunkContract, ...]
    micro_beats: tuple[VideoChunkContract, ...] = ()


def extract_entities(text: str) -> tuple[str, ...]:
    """Extract capitalized technical keywords and named entities without hallucination."""
    entities: list[str] = []
    seen: set[str] = set()

    # 1. Sentences: match capitalized words not at the first position of sentence
    sentences = re.split(r"[.?!]\s*", text)
    for sent in sentences:
        words = re.findall(r"\b[A-Za-z0-9_-]+\b", sent)
        if not words:
            continue
        for w in words[1:]:
            if w[0].isupper() and len(w) > 1 and w.lower() not in STOP_WORDS:
                clean_w = w.strip("-_")
                if clean_w and clean_w.lower() not in seen:
                    seen.add(clean_w.lower())
                    entities.append(clean_w)

    # 2. Known domain terms (case-insensitive keyword match, preserving canonical title case)
    for term in COMMON_TECH_TERMS:
        if re.search(r"\b" + re.escape(term) + r"\b", text, re.IGNORECASE):
            if term.lower() not in seen:
                seen.add(term.lower())
                entities.append(term)

    return tuple(entities)


def compute_reaction_metadata(
    start_second: float,
    end_second: float,
    text: str,
    stitched_data: StitchedVodData,
    youtube_heatmap: Sequence[tuple[float, float, float]] | None = None,
) -> ReactionMetadata:
    """Compute multimodal reaction signals across audio, visual, and lexical domains.

    Args:
        start_second: Chunk start time in seconds.
        end_second: Chunk end time in seconds.
        text: Transcribed text for the chunk.
        stitched_data: Global stitched VOD signals and baselines.
        youtube_heatmap: Optional YouTube retention heatmap tuples (start, end, value).

    Returns:
        ReactionMetadata with AudioReactionMetrics, VisualPacingMetrics,
        LexicalDiscourseMetrics, and composite_energy_score (0.0..1.0).
    """
    duration = max(0.1, end_second - start_second)

    # 1. Audio Reaction Metrics
    slice_rms = [
        f[1] for f in stitched_data.rms_frames if start_second <= f[0] <= end_second
    ]
    if slice_rms:
        rms_db_mean = float(np.mean(slice_rms))
        rms_db_peak = float(np.max(slice_rms))
        vocal_energy_var = (
            round(float(np.var(slice_rms)), 4) if len(slice_rms) >= 2 else 0.0
        )
    else:
        rms_db_mean = stitched_data.global_rms_mean
        rms_db_peak = stitched_data.global_rms_mean
        vocal_energy_var = 0.0

    if stitched_data.global_rms_std >= 1e-6:
        rms_zscore = round(
            (rms_db_mean - stitched_data.global_rms_mean)
            / stitched_data.global_rms_std,
            4,
        )
    else:
        rms_zscore = 0.0

    # Overlapping silence intervals
    total_silence = sum(
        max(0.0, min(end_second, s_end) - max(start_second, s_start))
        for s_start, s_end in stitched_data.silence_intervals
        if s_end > start_second and s_start < end_second
    )
    silence_ratio = round(max(0.0, min(1.0, total_silence / duration)), 4)

    audio_metrics = AudioReactionMetrics(
        rms_db_mean=round(rms_db_mean, 2),
        rms_db_peak=round(rms_db_peak, 2),
        rms_zscore=rms_zscore,
        silence_ratio=silence_ratio,
        vocal_energy_variance=vocal_energy_var,
    )

    # 2. Visual Pacing Metrics
    cuts_in_slice = [
        c
        for c in stitched_data.scene_cut_timestamps
        if start_second <= c <= end_second
    ]
    scene_cut_count = len(cuts_in_slice)
    scene_cuts_per_min = round((scene_cut_count / duration) * 60.0, 2)

    heatmap_peak: float | None = None
    heatmap_mean: float | None = None
    if youtube_heatmap:
        overlapping_heat = [
            val
            for h_start, h_end, val in youtube_heatmap
            if h_end > start_second and h_start < end_second
        ]
        if overlapping_heat:
            heatmap_peak = round(
                max(0.0, min(1.0, float(np.max(overlapping_heat)))), 4
            )
            heatmap_mean = round(
                max(0.0, min(1.0, float(np.mean(overlapping_heat)))), 4
            )

    visual_metrics = VisualPacingMetrics(
        scene_cut_count=scene_cut_count,
        scene_cuts_per_min=scene_cuts_per_min,
        youtube_heatmap_peak=heatmap_peak,
        youtube_heatmap_mean=heatmap_mean,
    )

    # 3. Lexical Discourse Metrics
    words = text.split()
    word_count = len(words)
    words_per_second = round(word_count / duration, 2)

    if stitched_data.global_wps_std >= 1e-6:
        wps_zscore = round(
            (words_per_second - stitched_data.global_wps_mean)
            / stitched_data.global_wps_std,
            4,
        )
    else:
        wps_zscore = 0.0

    text_lower = text.lower()
    has_question = ("?" in text) or any(
        text_lower.strip().startswith(q)
        for q in (
            "why ", "how ", "what ", "where ", "who ", "when ", "is it ", "can we ", "do you "
        )
    )

    tokens = set(re.findall(r"\b\w+\b", text_lower))
    has_contrarian = bool(tokens & CONTRARIAN_TOKENS)

    found_hooks: list[str] = []
    for pattern in HOOK_PATTERNS:
        if pattern in text_lower:
            found_hooks.append(pattern)
    hook_markers = tuple(found_hooks)

    entities = extract_entities(text)

    lexical_metrics = LexicalDiscourseMetrics(
        word_count=word_count,
        words_per_second=words_per_second,
        wps_zscore=wps_zscore,
        has_question=has_question,
        has_contrarian_marker=has_contrarian,
        hook_markers=hook_markers,
        entities=entities,
    )

    # 4. Composite Energy Score (0.0..1.0)
    rms_sigmoid = 1.0 / (1.0 + math.exp(-max(-8.0, min(8.0, rms_zscore))))
    wps_sigmoid = 1.0 / (1.0 + math.exp(-max(-8.0, min(8.0, wps_zscore))))
    cuts_norm = min(1.0, max(0.0, scene_cuts_per_min / 30.0))

    lexical_bonus = 0.0
    if hook_markers:
        lexical_bonus += min(0.10, 0.05 * len(hook_markers))
    if has_contrarian:
        lexical_bonus += 0.05
    if has_question:
        lexical_bonus += 0.05

    if heatmap_peak is not None:
        raw_energy = (
            0.35 * rms_sigmoid
            + 0.20 * wps_sigmoid
            + 0.15 * cuts_norm
            + 0.20 * heatmap_peak
            + lexical_bonus
        )
    else:
        raw_energy = (
            0.50 * rms_sigmoid
            + 0.25 * wps_sigmoid
            + 0.15 * cuts_norm
            + lexical_bonus
        )

    silence_penalty = silence_ratio * 0.40
    composite_energy = max(0.0, min(1.0, raw_energy * (1.0 - silence_penalty)))

    return ReactionMetadata(
        audio=audio_metrics,
        visual=visual_metrics,
        lexical=lexical_metrics,
        composite_energy_score=round(composite_energy, 4),
    )


class ParentChildVideoChunker:
    """Hierarchical chunking engine producing parent arcs and child micro-beats."""

    def __init__(
        self,
        embedding_provider: EmbeddingProvider | None = None,
        min_beat_duration: float = 6.0,
        max_beat_duration: float = 12.0,
        min_arc_duration: float = 30.0,
        max_arc_duration: float = 60.0,
        topic_shift_threshold: float = 0.55,
    ) -> None:
        self.embedding_provider = embedding_provider or HashBagEmbeddingProvider()
        self.min_beat_duration = min_beat_duration
        self.max_beat_duration = max_beat_duration
        self.min_arc_duration = min_arc_duration
        self.max_arc_duration = max_arc_duration
        self.topic_shift_threshold = topic_shift_threshold

    def _has_silence_gap(
        self,
        end_sec: float,
        next_start_sec: float,
        silence_intervals: Sequence[tuple[float, float]],
        min_gap: float,
    ) -> bool:
        """Check if an inter-segment or detected silence span meets min_gap."""
        if (next_start_sec - end_sec) >= (min_gap - 1e-3):
            return True
        for s_start, s_end in silence_intervals:
            if s_end > end_sec and s_start < next_start_sec:
                overlap = min(next_start_sec, s_end) - max(end_sec, s_start)
                if overlap >= (min_gap - 1e-3):
                    return True
            elif s_start >= (end_sec - 0.2) and s_end <= (next_start_sec + 0.2):
                if (s_end - s_start) >= (min_gap - 1e-3):
                    return True
        return False

    def chunk(
        self,
        stitched_data: StitchedVodData,
        *,
        youtube_heatmap: Sequence[tuple[float, float, float]] | None = None,
        track: RagTrackLabel = "general",
    ) -> ChunkingResult:
        """Partition stitched VOD data into hierarchical parent narrative arcs and micro-beats."""
        if not stitched_data.segments:
            return ChunkingResult(parent_arcs=(), micro_beats=())

        # -------------------------------------------------------------
        # Step A: Child Micro-Beat Grouping (6–12s)
        # -------------------------------------------------------------
        raw_beats: list[dict] = []
        curr_beat_segments: list[TranscriptSegmentContract] = []

        def flush_beat() -> None:
            if not curr_beat_segments:
                return
            b_start = curr_beat_segments[0].start_second
            b_end = curr_beat_segments[-1].end_second
            b_text = " ".join(s.text.strip() for s in curr_beat_segments)
            b_indices = tuple(s.segment_index for s in curr_beat_segments)
            raw_beats.append(
                {
                    "start_second": b_start,
                    "end_second": b_end,
                    "text": b_text,
                    "segment_indices": b_indices,
                }
            )
            curr_beat_segments.clear()

        n_segs = len(stitched_data.segments)
        for i, seg in enumerate(stitched_data.segments):
            curr_beat_segments.append(seg)
            dur = (
                curr_beat_segments[-1].end_second
                - curr_beat_segments[0].start_second
            )
            is_last = i == n_segs - 1

            if is_last:
                flush_beat()
                break

            next_seg = stitched_data.segments[i + 1]
            if dur >= self.min_beat_duration:
                # 1. Terminal / clause punctuation
                stripped = seg.text.strip()
                has_punc = bool(
                    stripped and stripped[-1] in (".", "?", "!", ";")
                )

                # 2. Silence gap >= 0.35s
                has_silence = self._has_silence_gap(
                    seg.end_second,
                    next_seg.start_second,
                    stitched_data.silence_intervals,
                    min_gap=0.35,
                )

                # 3. Adding next segment would exceed 12.0s
                next_dur = (
                    next_seg.end_second - curr_beat_segments[0].start_second
                )
                exceeds_max = next_dur > self.max_beat_duration

                if has_punc or has_silence or exceeds_max:
                    flush_beat()

        if curr_beat_segments:
            flush_beat()

        if not raw_beats:
            return ChunkingResult(parent_arcs=(), micro_beats=())

        # -------------------------------------------------------------
        # Step B: Parent Narrative Arc Grouping (30–60s) via Topic Valleys
        # -------------------------------------------------------------
        k_beats = len(raw_beats)
        if k_beats == 1:
            arc_groups = [[0]]
        else:
            beat_texts = [b["text"] for b in raw_beats]
            embeddings = self.embedding_provider.embed_texts(beat_texts)
            sims = [
                cosine_similarity(embeddings[j], embeddings[j + 1])
                for j in range(k_beats - 1)
            ]
            mean_sim = float(np.mean(sims)) if sims else 0.5
            std_sim = float(np.std(sims)) if sims else 0.0

            arc_groups = []
            start_idx = 0

            while start_idx < k_beats:
                curr_idx = start_idx
                cut_point: int | None = None

                while curr_idx < k_beats:
                    arc_dur = (
                        raw_beats[curr_idx]["end_second"]
                        - raw_beats[start_idx]["start_second"]
                    )

                    if curr_idx == k_beats - 1:
                        cut_point = curr_idx
                        break

                    # Topic-shift valley check at boundary after curr_idx
                    sim_val = sims[curr_idx]
                    is_valley = (
                        sim_val < (mean_sim - 0.5 * std_sim)
                    ) or (sim_val < self.topic_shift_threshold)

                    b_text = raw_beats[curr_idx]["text"].strip()
                    ends_punc = bool(b_text and b_text[-1] in (".", "?", "!"))
                    has_gap = self._has_silence_gap(
                        raw_beats[curr_idx]["end_second"],
                        raw_beats[curr_idx + 1]["start_second"],
                        stitched_data.silence_intervals,
                        min_gap=0.30,
                    )
                    valid_boundary = ends_punc or has_gap

                    # Ideal cut inside [min_arc_duration, max_arc_duration]
                    if (
                        self.min_arc_duration <= arc_dur <= self.max_arc_duration
                        and is_valley
                        and valid_boundary
                    ):
                        cut_point = curr_idx
                        break

                    # Boundary enforcement if exceeding max_arc_duration (60s)
                    next_dur = (
                        raw_beats[curr_idx + 1]["end_second"]
                        - raw_beats[start_idx]["start_second"]
                    )
                    if arc_dur >= self.max_arc_duration or next_dur > 65.0:
                        # Find strongest sentence/silence boundary in [45.0s, 65.0s]
                        best_cand = None
                        lowest_sim = 1e9
                        for c_idx in range(start_idx, curr_idx + 1):
                            c_dur = (
                                raw_beats[c_idx]["end_second"]
                                - raw_beats[start_idx]["start_second"]
                            )
                            if 45.0 <= c_dur <= 65.0:
                                c_text = raw_beats[c_idx]["text"].strip()
                                c_punc = bool(
                                    c_text and c_text[-1] in (".", "?", "!")
                                )
                                c_gap = (
                                    self._has_silence_gap(
                                        raw_beats[c_idx]["end_second"],
                                        raw_beats[c_idx + 1]["start_second"],
                                        stitched_data.silence_intervals,
                                        min_gap=0.30,
                                    )
                                    if c_idx < k_beats - 1
                                    else True
                                )
                                if c_punc or c_gap:
                                    c_sim = (
                                        sims[c_idx]
                                        if c_idx < k_beats - 1
                                        else 0.0
                                    )
                                    if c_sim < lowest_sim:
                                        lowest_sim = c_sim
                                        best_cand = c_idx

                        cut_point = (
                            best_cand if best_cand is not None else curr_idx
                        )
                        break

                    curr_idx += 1

                if cut_point is None:
                    cut_point = k_beats - 1

                arc_groups.append(list(range(start_idx, cut_point + 1)))
                start_idx = cut_point + 1

            # Merge trailing small fragment (< 15s) into previous parent arc if duration <= 65s
            if len(arc_groups) > 1:
                last_grp = arc_groups[-1]
                last_dur = (
                    raw_beats[last_grp[-1]]["end_second"]
                    - raw_beats[last_grp[0]]["start_second"]
                )
                if last_dur < 15.0:
                    prev_grp = arc_groups[-2]
                    combined_dur = (
                        raw_beats[last_grp[-1]]["end_second"]
                        - raw_beats[prev_grp[0]]["start_second"]
                    )
                    if combined_dur <= 65.0:
                        prev_grp.extend(last_grp)
                        arc_groups.pop()

        # -------------------------------------------------------------
        # Step C & D: Parent-First Contract Instantiation
        # -------------------------------------------------------------
        video_id = stitched_data.video_id or "vod"
        parent_arcs: list[VideoChunkContract] = []
        micro_beats: list[VideoChunkContract] = []

        global_beat_idx = 0
        for p_idx, beat_indices in enumerate(arc_groups):
            arc_beat_objs = [raw_beats[idx] for idx in beat_indices]
            arc_start = round(arc_beat_objs[0]["start_second"], 3)
            arc_end = round(arc_beat_objs[-1]["end_second"], 3)
            arc_text = " ".join(b["text"] for b in arc_beat_objs)
            arc_seg_indices = tuple(
                seg_idx
                for b in arc_beat_objs
                for seg_idx in b["segment_indices"]
            )

            arc_reaction = compute_reaction_metadata(
                start_second=arc_start,
                end_second=arc_end,
                text=arc_text,
                stitched_data=stitched_data,
                youtube_heatmap=youtube_heatmap,
            )

            parent_chunk = VideoChunkContract(
                chunk_id=f"{video_id}:parent_arc:{p_idx:04d}",
                video_id=video_id,
                track=track,
                chunk_level="parent_arc",
                parent_chunk_id=None,
                start_second=arc_start,
                end_second=arc_end,
                text=arc_text,
                segment_indices=arc_seg_indices,
                reaction=arc_reaction,
            )
            parent_arcs.append(parent_chunk)

            for b in arc_beat_objs:
                b_start = round(b["start_second"], 3)
                b_end = round(b["end_second"], 3)
                b_reaction = compute_reaction_metadata(
                    start_second=b_start,
                    end_second=b_end,
                    text=b["text"],
                    stitched_data=stitched_data,
                    youtube_heatmap=youtube_heatmap,
                )
                beat_chunk = VideoChunkContract(
                    chunk_id=f"{video_id}:micro_beat:{global_beat_idx:04d}",
                    video_id=video_id,
                    track=track,
                    chunk_level="micro_beat",
                    parent_chunk_id=parent_chunk.chunk_id,
                    start_second=b_start,
                    end_second=b_end,
                    text=b["text"],
                    segment_indices=b["segment_indices"],
                    reaction=b_reaction,
                )
                micro_beats.append(beat_chunk)
                global_beat_idx += 1

        return ChunkingResult(
            parent_arcs=tuple(parent_arcs),
            micro_beats=tuple(micro_beats),
        )
