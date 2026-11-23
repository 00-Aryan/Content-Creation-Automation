"""Hybrid RRF Retriever & Temporal NMS for Video RAG Foundation.

Combines BM25 lexical search (SQLite FTS5) with dense cosine semantic search (ChromaDB),
fuses candidate rankings using Reciprocal Rank Fusion (RRF), expands winning micro-beats
to parent narrative arcs, and applies temporal Non-Maximum Suppression (NMS).
"""

from typing import Sequence

from content_creation.clipper.embeddings import EmbeddingProvider
from content_creation.clipper.rag_store import VideoRAGStore
from content_creation.contracts.video_rag import (
    RetrievalQueryContract,
    RetrievedArcCandidate,
    VideoChunkContract,
)

PRESET_HIGHLIGHT_QUERIES = (
    "intense reaction or clutch",
    "surprising insight or benchmark",
    "contrarian take",
)


def temporal_iou(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    """Compute 1D Temporal Intersection-over-Union between two time spans."""
    intersection = max(0.0, min(a_end, b_end) - max(a_start, b_start))
    union = max(a_end, b_end) - min(a_start, b_start)
    if union <= 0.0:
        return 0.0
    return float(round(intersection / union, 4))


class VideoRAGRetriever:
    """Hybrid RRF retrieval engine with Temporal NMS across parent video arcs."""

    def __init__(
        self,
        store: VideoRAGStore,
        embedding_provider: EmbeddingProvider,
    ) -> None:
        self.store = store
        self.embedding_provider = embedding_provider

    def retrieve(
        self, query: RetrievalQueryContract
    ) -> list[RetrievedArcCandidate]:
        """Execute hybrid search, RRF rank fusion, parent expansion, and temporal NMS."""
        ranked_lists: list[list[VideoChunkContract]] = []

        # -------------------------------------------------------------
        # 1. Candidate Retrieval (Mode A vs Mode B)
        # -------------------------------------------------------------
        if query.mode == "intra_vod_highlights" and not query.query_text:
            # Seed 1: Highest composite energy micro-beats
            energy_beats = self.store.list_filtered_micro_beats(query, limit=40)
            if energy_beats:
                ranked_lists.append(energy_beats)

            # Seeds 2+: Preset thematic queries (dense + BM25)
            for preset_q in PRESET_HIGHLIGHT_QUERIES:
                dense_hits = self.store.search_dense_micro_beats(
                    preset_q, query, limit=20
                )
                if dense_hits:
                    ranked_lists.append([chunk for chunk, _ in dense_hits])

                bm25_hits = self.store.search_bm25_micro_beats(
                    preset_q, query, limit=20
                )
                if bm25_hits:
                    ranked_lists.append([chunk for chunk, _ in bm25_hits])

        else:
            # Mode B: Explicit query_text (cross-VOD or targeted intra-VOD)
            target_query = query.query_text or "highlight"

            bm25_hits = self.store.search_bm25_micro_beats(
                target_query, query, limit=30
            )
            if bm25_hits:
                ranked_lists.append([chunk for chunk, _ in bm25_hits])

            dense_hits = self.store.search_dense_micro_beats(
                target_query, query, limit=30
            )
            if dense_hits:
                ranked_lists.append([chunk for chunk, _ in dense_hits])

        if not ranked_lists:
            # Fallback to filtered micro-beats if searches returned empty
            fallback = self.store.list_filtered_micro_beats(query, limit=query.top_k * 4)
            if fallback:
                ranked_lists.append(fallback)
            else:
                return []

        # -------------------------------------------------------------
        # 2. Reciprocal Rank Fusion (RRF)
        # -------------------------------------------------------------
        beat_map: dict[str, VideoChunkContract] = {}
        rrf_scores: dict[str, float] = {}

        for rank_list in ranked_lists:
            for rank_idx, beat in enumerate(rank_list, start=1):
                cid = beat.chunk_id
                beat_map[cid] = beat
                rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (60.0 + rank_idx))

        # Add composite energy score bonus
        final_beat_scores: dict[str, float] = {}
        for cid, rrf_val in rrf_scores.items():
            b = beat_map[cid]
            final_beat_scores[cid] = rrf_val + (
                0.25 * b.reaction.composite_energy_score
            )

        # -------------------------------------------------------------
        # 3. Parent Narrative Arc Expansion
        # -------------------------------------------------------------
        parent_candidate_beats: dict[str, list[str]] = {}
        parent_max_score: dict[str, float] = {}

        for cid, score in final_beat_scores.items():
            b = beat_map[cid]
            parent_id = b.parent_chunk_id
            if not parent_id:
                continue

            if parent_id not in parent_candidate_beats:
                parent_candidate_beats[parent_id] = []
                parent_max_score[parent_id] = score
            else:
                parent_candidate_beats[parent_id].append(cid)
                if score > parent_max_score[parent_id]:
                    parent_max_score[parent_id] = score

            if cid not in parent_candidate_beats[parent_id]:
                parent_candidate_beats[parent_id].append(cid)

        # Hydrate parent chunks
        parent_ids = list(parent_candidate_beats.keys())
        hydrated_parents = self.store.get_chunks_by_ids(parent_ids)

        parent_candidates: list[tuple[VideoChunkContract, float, tuple[str, ...]]] = []
        for pid, matched_beats in parent_candidate_beats.items():
            p_chunk = hydrated_parents.get(pid)
            if not p_chunk:
                continue

            dur = p_chunk.end_second - p_chunk.start_second
            if not (query.min_duration_sec <= dur <= query.max_duration_sec):
                continue

            # Base score from top micro-beat + multi-beat coverage bonus
            coverage_bonus = 0.05 * (len(matched_beats) - 1)
            total_arc_score = parent_max_score[pid] + coverage_bonus
            parent_candidates.append(
                (p_chunk, total_arc_score, tuple(matched_beats))
            )

        # Sort candidate parent arcs descending by score
        parent_candidates.sort(key=lambda item: item[1], reverse=True)

        # -------------------------------------------------------------
        # 4. Temporal Non-Maximum Suppression (NMS) (IoU > 0.30)
        # -------------------------------------------------------------
        kept_candidates: list[RetrievedArcCandidate] = []

        for p_chunk, arc_score, matched_beat_ids in parent_candidates:
            suppress = False
            for kept in kept_candidates:
                # NMS only suppresses overlapping arcs from the SAME video
                if kept.parent_chunk.video_id == p_chunk.video_id:
                    iou = temporal_iou(
                        p_chunk.start_second,
                        p_chunk.end_second,
                        kept.parent_chunk.start_second,
                        kept.parent_chunk.end_second,
                    )
                    if iou > 0.30:
                        suppress = True
                        break

            if not suppress:
                kept_candidates.append(
                    RetrievedArcCandidate(
                        parent_chunk=p_chunk,
                        rrf_score=round(arc_score, 4),
                        matched_micro_beats=matched_beat_ids,
                    )
                )
                if len(kept_candidates) >= query.top_k:
                    break

        return kept_candidates
