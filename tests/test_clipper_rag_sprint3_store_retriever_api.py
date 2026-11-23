"""Unit & Integration tests for Sprint 3 (Video RAG Tiers 3 & 4).

100% offline, zero network dependencies, executing with high signal and fast performance.
Covers:
1. Hybrid Store & Cross-VOD Search across SQLite FTS5 BM25, Chroma/InMemory dense, and hard pre-filters.
2. Temporal Non-Maximum Suppression (NMS, IoU > 0.30) suppressing same-VOD overlaps while preserving cross-VOD matches.
3. Intra-VOD Highlight Seeding with query_text=None boosting high-energy reaction arcs over calm arcs.
4. Overlay Numeric Guardrail detecting hallucinated/ungrounded numbers/units and approving grounded numbers.
5. FastAPI Async Batch Progress, Cross-VOD Search, and Shot Sheet Markdown download export.
"""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from content_creation.api.app import app
from content_creation.api.routes.clipper import (
    CLIPPER_JOBS,
    get_intake_service,
    get_rag_pipeline,
    get_renderer,
    get_scoring_pipeline,
)
from content_creation.clipper import (
    ChunkingResult,
    HashBagEmbeddingProvider,
    InMemoryVectorIndex,
    RagScoredClipResult,
    VideoRAGRetriever,
    VideoRAGStore,
    VideoRagClipPipeline,
    temporal_iou,
    verify_overlay_numbers,
)
from content_creation.contracts.agency import StrategistCritiqueContract
from content_creation.contracts.clipper import (
    ClipCutRangeContract,
    ClipEDLContract,
    TranscriptSegmentContract,
    VideoSourceContract,
)
from content_creation.contracts.video_rag import (
    AudioReactionMetrics,
    LexicalDiscourseMetrics,
    ReactionMetadata,
    RetrievalQueryContract,
    RetrievedArcCandidate,
    VideoChunkContract,
    VisualPacingMetrics,
)


def _make_dummy_reaction(
    *,
    rms_zscore: float = 1.2,
    silence_ratio: float = 0.10,
    energy: float = 0.80,
    scene_cuts_per_min: float = 14.0,
    heatmap_peak: float | None = 0.85,
    entities: tuple[str, ...] = ("Transformer", "Attention"),
) -> ReactionMetadata:
    return ReactionMetadata(
        audio=AudioReactionMetrics(
            rms_db_mean=-20.0,
            rms_db_peak=-12.0,
            rms_zscore=rms_zscore,
            silence_ratio=silence_ratio,
            vocal_energy_variance=0.05,
        ),
        visual=VisualPacingMetrics(
            scene_cut_count=8,
            scene_cuts_per_min=scene_cuts_per_min,
            youtube_heatmap_peak=heatmap_peak,
            youtube_heatmap_mean=0.60,
        ),
        lexical=LexicalDiscourseMetrics(
            word_count=50,
            words_per_second=2.5,
            wps_zscore=0.8,
            has_question=False,
            has_contrarian_marker=False,
            hook_markers=(),
            entities=entities,
        ),
        composite_energy_score=energy,
    )


# =====================================================================
# 1. Hybrid Store & Cross-VOD Search Tests
# =====================================================================


class TestHybridStoreAndCrossVodSearch:
    """Test SQLite FTS5 BM25 + dense search and hard SQL pre-filtering."""

    def test_cross_vod_hybrid_search_and_filters(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test_rag.db"
        chroma_dir = tmp_path / "chroma"
        emb = HashBagEmbeddingProvider(dimension=64)
        vector_backend = InMemoryVectorIndex()

        store = VideoRAGStore(
            db_path=db_path,
            chroma_dir=chroma_dir,
            embedding_provider=emb,
            vector_backend=vector_backend,
        )

        # Video 1: AI Tech Lecture
        parent_ai = VideoChunkContract(
            chunk_id="vid_ai:parent_arc:0000",
            video_id="vid_ai",
            track="ai_tech_edu",
            chunk_level="parent_arc",
            parent_chunk_id=None,
            start_second=10.0,
            end_second=50.0,
            text="Attention mechanisms in Transformer architectures enable unprecedented scaling across distributed GPUs.",
            segment_indices=(0, 1),
            reaction=_make_dummy_reaction(
                energy=0.88, entities=("Transformer", "Attention")
            ),
        )
        beat_ai_1 = VideoChunkContract(
            chunk_id="vid_ai:micro_beat:0000",
            video_id="vid_ai",
            track="ai_tech_edu",
            chunk_level="micro_beat",
            parent_chunk_id=parent_ai.chunk_id,
            start_second=10.0,
            end_second=22.0,
            text="Attention mechanisms in Transformer architectures route information dynamically.",
            segment_indices=(0,),
            reaction=_make_dummy_reaction(
                energy=0.85, entities=("Transformer", "Attention")
            ),
        )
        beat_ai_2 = VideoChunkContract(
            chunk_id="vid_ai:micro_beat:0001",
            video_id="vid_ai",
            track="ai_tech_edu",
            chunk_level="micro_beat",
            parent_chunk_id=parent_ai.chunk_id,
            start_second=22.0,
            end_second=50.0,
            text="This enables unprecedented scaling across distributed GPUs for training large models.",
            segment_indices=(1,),
            reaction=_make_dummy_reaction(energy=0.75, entities=()),
        )

        # Video 2: Gaming Esports Match
        parent_game = VideoChunkContract(
            chunk_id="vid_game:parent_arc:0000",
            video_id="vid_game",
            track="gaming_esports",
            chunk_level="parent_arc",
            parent_chunk_id=None,
            start_second=100.0,
            end_second=140.0,
            text="An unbelievable clutch defense in the grand finals tournament against all odds.",
            segment_indices=(10, 11),
            reaction=_make_dummy_reaction(
                energy=0.92,
                entities=("Tournament",),
                silence_ratio=0.05,
                rms_zscore=2.1,
            ),
        )
        beat_game_1 = VideoChunkContract(
            chunk_id="vid_game:micro_beat:0000",
            video_id="vid_game",
            track="gaming_esports",
            chunk_level="micro_beat",
            parent_chunk_id=parent_game.chunk_id,
            start_second=100.0,
            end_second=120.0,
            text="An unbelievable clutch defense in the grand finals tournament against all odds.",
            segment_indices=(10,),
            reaction=_make_dummy_reaction(energy=0.90, entities=("Tournament",)),
        )

        # Index both chunk results
        res_ai = ChunkingResult(
            parent_arcs=(parent_ai,), micro_beats=(beat_ai_1, beat_ai_2)
        )
        res_game = ChunkingResult(
            parent_arcs=(parent_game,), micro_beats=(beat_game_1,)
        )

        count_ai = store.index_chunks(res_ai)
        count_game = store.index_chunks(res_game)
        assert count_ai == 3
        assert count_game == 2

        # 1. Test FTS5 BM25 search for "Transformer Attention"
        query_ai = RetrievalQueryContract(
            mode="cross_vod_search",
            query_text="Transformer Attention",
            track="ai_tech_edu",
            top_k=5,
        )
        bm25_hits = store.search_bm25_micro_beats(
            "Transformer Attention", query_ai
        )
        assert len(bm25_hits) >= 1
        assert bm25_hits[0][0].chunk_id == "vid_ai:micro_beat:0000"

        # 2. Test dense vector search for "clutch tournament"
        query_game = RetrievalQueryContract(
            mode="cross_vod_search",
            query_text="clutch tournament finals",
            track="gaming_esports",
            top_k=5,
        )
        dense_hits = store.search_dense_micro_beats(
            "clutch tournament finals", query_game
        )
        assert len(dense_hits) >= 1
        assert dense_hits[0][0].video_id == "vid_game"

        # 3. Test hard pre-filters (track rejection & required_entities)
        query_filter_fail = RetrievalQueryContract(
            mode="cross_vod_search",
            query_text="Transformer",
            track="gaming_esports",  # Gaming track filter should exclude AI video
            top_k=5,
        )
        bm25_filtered = store.search_bm25_micro_beats(
            "Transformer", query_filter_fail
        )
        assert len(bm25_filtered) == 0

        query_entities = RetrievalQueryContract(
            mode="cross_vod_search",
            query_text="Transformer",
            required_entities=("Attention",),
            top_k=5,
        )
        bm25_ent = store.search_bm25_micro_beats("Transformer", query_entities)
        assert len(bm25_ent) >= 1
        assert "Attention" in bm25_ent[0][0].reaction.lexical.entities


# =====================================================================
# 2. Temporal NMS Tests (IoU > 0.30)
# =====================================================================


class TestTemporalNMS:
    """Test 1D temporal IoU calculation and suppression across parent arcs."""

    def test_temporal_iou_bounds(self) -> None:
        # Non-overlapping
        assert temporal_iou(0.0, 10.0, 10.0, 20.0) == 0.0
        assert temporal_iou(0.0, 10.0, 20.0, 30.0) == 0.0
        # Identical
        assert temporal_iou(10.0, 30.0, 10.0, 30.0) == 1.0
        # Partial overlap (10s overlap in [10s, 30s] -> [10, 20] / [0, 30] = 10 / 30 = 0.3333)
        assert abs(temporal_iou(0.0, 20.0, 10.0, 30.0) - 0.3333) < 1e-3

    def test_retriever_temporal_nms_suppression(self, tmp_path: Path) -> None:
        """Suppresses lower-scoring candidate on the same video if IoU > 0.30, but keeps cross-video."""
        db_path = tmp_path / "nms_test.db"
        chroma_dir = tmp_path / "chroma"
        emb = HashBagEmbeddingProvider(dimension=64)
        backend = InMemoryVectorIndex()
        store = VideoRAGStore(
            db_path=db_path,
            chroma_dir=chroma_dir,
            embedding_provider=emb,
            vector_backend=backend,
        )

        # Video A: Two heavily overlapping parent arcs (IoU = 20 / 40 = 0.50 > 0.30)
        # Arc A1: [10.0s, 40.0s] (high energy)
        # Arc A2: [20.0s, 50.0s] (lower energy, should be suppressed by NMS)
        arc_a1 = VideoChunkContract(
            chunk_id="vid_a:parent_arc:0001",
            video_id="vid_a",
            chunk_level="parent_arc",
            start_second=10.0,
            end_second=40.0,
            text="Primary winning arc on video A with maximum viral score.",
            segment_indices=(0,),
            reaction=_make_dummy_reaction(energy=0.95),
        )
        beat_a1 = VideoChunkContract(
            chunk_id="vid_a:micro_beat:0001",
            video_id="vid_a",
            chunk_level="micro_beat",
            parent_chunk_id=arc_a1.chunk_id,
            start_second=10.0,
            end_second=22.0,
            text="Primary winning arc on video A with maximum viral score.",
            segment_indices=(0,),
            reaction=_make_dummy_reaction(energy=0.95),
        )

        arc_a2 = VideoChunkContract(
            chunk_id="vid_a:parent_arc:0002",
            video_id="vid_a",
            chunk_level="parent_arc",
            start_second=20.0,
            end_second=50.0,
            text="Secondary overlapping arc on video A that should be suppressed by NMS.",
            segment_indices=(1,),
            reaction=_make_dummy_reaction(energy=0.60),
        )
        beat_a2 = VideoChunkContract(
            chunk_id="vid_a:micro_beat:0002",
            video_id="vid_a",
            chunk_level="micro_beat",
            parent_chunk_id=arc_a2.chunk_id,
            start_second=20.0,
            end_second=32.0,
            text="Secondary overlapping arc on video A that should be suppressed by NMS.",
            segment_indices=(1,),
            reaction=_make_dummy_reaction(energy=0.60),
        )

        # Video B: Same timestamp span [10.0s, 40.0s], but from a DIFFERENT video!
        # Must NOT be suppressed by Video A!
        arc_b = VideoChunkContract(
            chunk_id="vid_b:parent_arc:0001",
            video_id="vid_b",
            chunk_level="parent_arc",
            start_second=10.0,
            end_second=40.0,
            text="Distinct video B candidate sharing the same timestamps.",
            segment_indices=(0,),
            reaction=_make_dummy_reaction(energy=0.90),
        )
        beat_b = VideoChunkContract(
            chunk_id="vid_b:micro_beat:0001",
            video_id="vid_b",
            chunk_level="micro_beat",
            parent_chunk_id=arc_b.chunk_id,
            start_second=10.0,
            end_second=22.0,
            text="Distinct video B candidate sharing the same timestamps.",
            segment_indices=(0,),
            reaction=_make_dummy_reaction(energy=0.90),
        )

        res = ChunkingResult(
            parent_arcs=(arc_a1, arc_a2, arc_b),
            micro_beats=(beat_a1, beat_a2, beat_b),
        )
        store.index_chunks(res)

        retriever = VideoRAGRetriever(store=store, embedding_provider=emb)
        query = RetrievalQueryContract(
            mode="cross_vod_search",
            query_text="video arc candidate",
            top_k=10,
        )
        candidates = retriever.retrieve(query)

        candidate_ids = [c.parent_chunk.chunk_id for c in candidates]
        # arc_a1 is kept
        assert "vid_a:parent_arc:0001" in candidate_ids
        # arc_a2 is suppressed on the same video due to IoU > 0.30
        assert "vid_a:parent_arc:0002" not in candidate_ids
        # arc_b is kept because it belongs to vid_b!
        assert "vid_b:parent_arc:0001" in candidate_ids


# =====================================================================
# 3. Intra-VOD Highlight Seeding Tests
# =====================================================================


class TestIntraVodHighlightSeeding:
    """Test mode='intra_vod_highlights' ranking high energy reaction arcs above calm arcs."""

    def test_intra_vod_highlights_with_none_query_text(self, tmp_path: Path) -> None:
        db_path = tmp_path / "highlight_test.db"
        chroma_dir = tmp_path / "chroma"
        emb = HashBagEmbeddingProvider(dimension=64)
        backend = InMemoryVectorIndex()
        store = VideoRAGStore(
            db_path=db_path,
            chroma_dir=chroma_dir,
            embedding_provider=emb,
            vector_backend=backend,
        )

        # High energy hype arc
        arc_hype = VideoChunkContract(
            chunk_id="vid_vod:parent_arc:0001",
            video_id="vid_vod",
            chunk_level="parent_arc",
            start_second=10.0,
            end_second=45.0,
            text="Massive clutch play and shocking revelation in competitive play.",
            segment_indices=(0,),
            reaction=_make_dummy_reaction(
                rms_zscore=2.2, energy=0.92, heatmap_peak=0.95
            ),
        )
        beat_hype = VideoChunkContract(
            chunk_id="vid_vod:micro_beat:0001",
            video_id="vid_vod",
            chunk_level="micro_beat",
            parent_chunk_id=arc_hype.chunk_id,
            start_second=10.0,
            end_second=22.0,
            text="Massive clutch play and shocking revelation in competitive play.",
            segment_indices=(0,),
            reaction=_make_dummy_reaction(
                rms_zscore=2.2, energy=0.92, heatmap_peak=0.95
            ),
        )

        # Calm routine arc
        arc_calm = VideoChunkContract(
            chunk_id="vid_vod:parent_arc:0002",
            video_id="vid_vod",
            chunk_level="parent_arc",
            start_second=100.0,
            end_second=135.0,
            text="Standard administrative overview and routine logistics notes.",
            segment_indices=(1,),
            reaction=_make_dummy_reaction(
                rms_zscore=-1.2, energy=0.35, heatmap_peak=0.20
            ),
        )
        beat_calm = VideoChunkContract(
            chunk_id="vid_vod:micro_beat:0002",
            video_id="vid_vod",
            chunk_level="micro_beat",
            parent_chunk_id=arc_calm.chunk_id,
            start_second=100.0,
            end_second=112.0,
            text="Standard administrative overview and routine logistics notes.",
            segment_indices=(1,),
            reaction=_make_dummy_reaction(
                rms_zscore=-1.2, energy=0.35, heatmap_peak=0.20
            ),
        )

        store.index_chunks(
            ChunkingResult(
                parent_arcs=(arc_hype, arc_calm),
                micro_beats=(beat_hype, beat_calm),
            )
        )

        retriever = VideoRAGRetriever(store=store, embedding_provider=emb)
        query = RetrievalQueryContract(
            mode="intra_vod_highlights",
            video_id="vid_vod",
            query_text=None,
            top_k=2,
        )
        candidates = retriever.retrieve(query)

        assert len(candidates) == 2
        # Hype arc must rank ahead of calm arc
        assert candidates[0].parent_chunk.chunk_id == "vid_vod:parent_arc:0001"
        assert candidates[0].rrf_score > candidates[1].rrf_score


# =====================================================================
# 4. Overlay Numeric Guardrail Tests
# =====================================================================


class TestOverlayNumericGuardrail:
    """Test detection of ungrounded numbers/units and approval of grounded numbers."""

    def test_guardrail_rejects_hallucinated_cooldown(self) -> None:
        # Transcript states "12 second cooldown"
        transcript = (
            "In this balance patch, they nerfed the 12 second cooldown to make it fairer. "
            "Players must be more careful with spell timing."
        )

        # Cut claims "18s CD Nerf!" (18 was never mentioned in the transcript)
        bad_cut = ClipCutRangeContract(
            start_second=10.0,
            end_second=25.0,
            spoken_text="they nerfed the 12 second cooldown",
            overlay_text="18s CD Nerf!",
        )

        report = verify_overlay_numbers([bad_cut], transcript)
        assert report.passed is False
        assert report.numeric_delta_verified is False
        assert len(report.unverified_numbers) >= 1
        assert any("18" in tok for tok in report.unverified_numbers)

    def test_guardrail_accepts_grounded_cooldown(self) -> None:
        # Transcript states "12 second cooldown"
        transcript = (
            "In this balance patch, they nerfed the 12 second cooldown to make it fairer."
        )

        # Cut claims "12s CD Nerf!" (grounded via s/cd mapping to second/cooldown)
        good_cut = ClipCutRangeContract(
            start_second=10.0,
            end_second=25.0,
            spoken_text="they nerfed the 12 second cooldown",
            overlay_text="12s CD Nerf!",
        )

        report = verify_overlay_numbers([good_cut], transcript)
        assert report.passed is True
        assert report.numeric_delta_verified is True
        assert len(report.unverified_numbers) == 0


# =====================================================================
# 5. FastAPI Async Progress, Search & Shot Sheet Export Tests
# =====================================================================


class TestFastAPIAsyncAndRagEndpoints:
    """Test background processing, cross-VOD search endpoint, and shot sheet markdown download."""

    @pytest.fixture(autouse=True)
    def clean_jobs(self) -> None:
        CLIPPER_JOBS.clear()

    def test_fastapi_async_background_job_and_polling(
        self, tmp_path: Path
    ) -> None:
        # The new background flow derives job_id from the YouTube video ID
        # (yt_mock1234567) before downloading, then calls intake inside the worker.
        mock_source = VideoSourceContract(
            job_id="yt_mock1234567",
            source_url="https://youtube.com/watch?v=mock1234567",
            local_video_path="/mock/source.mp4",
            title="Async Video Ingestion",
            duration_seconds=120.0,
            transcript_source="youtube_manual",
            segments=(
                TranscriptSegmentContract(
                    segment_index=0,
                    start_second=10.0,
                    end_second=22.0,
                    text="First spoken segment in async job.",
                ),
            ),
        )

        class MockIntake:
            def ingest_youtube_url(self, url: str, workspace_dir: Path):
                return mock_source

        class MockPipeline:
            def generate_ranked_clips(self, source: Any, **kwargs: Any):
                return []

        app.dependency_overrides[get_intake_service] = lambda: MockIntake()
        app.dependency_overrides[get_scoring_pipeline] = lambda: MockPipeline()

        client = TestClient(app)
        try:
            # 1. Trigger background job — returns 201 immediately with stage='downloading'
            resp = client.post(
                "/clipper/jobs",
                json={
                    "youtube_url": "https://youtube.com/watch?v=mock1234567",
                    "background": True,
                },
            )
            assert resp.status_code == 201
            data = resp.json()
            # job_id is now derived from the URL video ID, not from MockIntake
            assert data["job_id"] == "yt_mock1234567"
            # TestClient runs background tasks synchronously so status is completed
            assert data["status"] in ("processing", "completed")

            # 2. Poll job status
            poll_resp = client.get(f"/clipper/jobs/{data['job_id']}")
            assert poll_resp.status_code == 200
            poll_data = poll_resp.json()
            assert poll_data["status"] == "completed"
            assert (
                poll_data["completed_batches"] == poll_data["total_batches"]
            )
        finally:
            app.dependency_overrides.clear()

    def test_fastapi_search_endpoint(self) -> None:
        mock_rag_pipeline = MagicMock(spec=VideoRagClipPipeline)

        mock_cut = ClipCutRangeContract(
            start_second=10.0,
            end_second=25.0,
            spoken_text="Transformer scaling laws in practice.",
            overlay_text="Scaling Laws",
            beat_role="hook",
            pacing_cue="rapid",
        )
        mock_edl = ClipEDLContract(
            clip_id="clip_search_001",
            job_id="job_search_001",
            title="Transformer Scaling Laws",
            layout_preset="center_9_16",
            facecam_corner="top_right",
            cuts=(mock_cut,),
            total_duration_seconds=15.0,
            publish_confidence=0.88,
        )
        mock_critique = StrategistCritiqueContract.from_scores(
            hook_tension_score=8.5,
            info_density_score=8.0,
            value_delta_score=7.8,
            technical_precision_score=8.2,
        )
        mock_arc = RetrievedArcCandidate(
            parent_chunk=VideoChunkContract(
                chunk_id="vid_ai:parent_arc:0001",
                video_id="vid_ai",
                chunk_level="parent_arc",
                start_second=10.0,
                end_second=25.0,
                text="Transformer scaling laws in practice.",
                segment_indices=(0,),
                reaction=_make_dummy_reaction(
                    energy=0.85, entities=("Transformer",)
                ),
            ),
            rrf_score=0.94,
        )
        mock_scored = RagScoredClipResult(
            edl=mock_edl,
            critique=mock_critique,
            arc=mock_arc,
            overlay_guardrail=verify_overlay_numbers(
                [mock_cut], "Transformer scaling laws in practice."
            ),
            used_fallback=True,
        )
        mock_rag_pipeline.search_library.return_value = [mock_scored]

        app.dependency_overrides[get_rag_pipeline] = lambda: mock_rag_pipeline

        client = TestClient(app)
        try:
            resp = client.post(
                "/clipper/search",
                json={
                    "query_text": "Transformer scaling",
                    "mode": "cross_vod_search",
                    "track": "ai_tech_edu",
                    "top_k": 3,
                },
            )
            assert resp.status_code == 200
            items = resp.json()
            assert len(items) == 1
            assert items[0]["clip_id"] == "clip_search_001"
            assert items[0]["video_id"] == "vid_ai"
            assert items[0]["reaction_summary"]["rrf_score"] == 0.94
            assert items[0]["overlay_guardrail"]["passed"] is True
        finally:
            app.dependency_overrides.clear()

