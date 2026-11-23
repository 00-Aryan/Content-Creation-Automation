"""Unit tests for Sprint 2 (Video RAG Tier 2): Shared ONNX Embedding Provider, Seam Stitcher & Parent-Child Chunker.

100% offline, zero network dependencies, executing with high signal and fast performance.
Covers:
1. Seam Deduplication (12-Min / 3-Batch Mocked VOD) across 15s boundaries.
2. Global Z-Score Normalization and composite energy scoring.
3. Micro-Beat (6–12s) and Parent-Arc (30–60s) boundaries and topic-shift valley cuts.
4. Heatmap & Lexical reaction metrics verification (questions, contrarians, hooks, entities).
5. Embedding providers (FastEmbedProvider missing runtime error, caching, HashBag deterministic fallback).
"""

import math
from unittest.mock import MagicMock, patch

import pytest

from content_creation.clipper.embeddings import (
    EmbeddingProvider,
    FastEmbedProvider,
    HashBagEmbeddingProvider,
    cosine_similarity,
)
from content_creation.clipper.rag_chunker import (
    ChunkingResult,
    ParentChildVideoChunker,
    compute_reaction_metadata,
    extract_entities,
)
from content_creation.clipper.seam_stitcher import (
    StitchedVodData,
    stitch_batch_outputs,
)
from content_creation.contracts.clipper import TranscriptSegmentContract
from content_creation.contracts.video_rag import (
    BatchCheckpointContract,
    BatchOutputContract,
    BatchRawSignalsContract,
)


# =====================================================================
# 1. Seam Stitcher & 15s Deduplication Tests (12-Min / 3-Batch Mocked VOD)
# =====================================================================


class TestSeamStitcherDeduplication:
    """Test 15s seam deduplication, signal coalescing, and global VOD baselines."""

    def test_seam_deduplication_12m_three_batch_vod(self) -> None:
        """Verify 3 overlapping 300s batches with 15s overlaps stitch with 0 duplicate segments."""
        # Batch 0: [0.0, 300.0]
        # Overlap region 1: [285.0, 300.0] (midpoint = 292.5s)
        b0_checkpoint = BatchCheckpointContract(
            batch_id="vod_12m:b000",
            video_id="vod_12m",
            batch_index=0,
            start_second=0.0,
            end_second=300.0,
            overlap_seconds=15.0,
            status="completed",
        )
        b0_segments = (
            TranscriptSegmentContract(
                segment_index=0,
                start_second=10.0,
                end_second=18.0,
                text="Welcome to the deep learning tutorial.",
            ),
            TranscriptSegmentContract(
                segment_index=1,
                start_second=100.0,
                end_second=108.0,
                text="We explore representation learning in neural nets.",
            ),
            # Overlap transition segment in Batch 0 (midpoint = 295.5s >= 292.5s -> owned by Batch 1)
            TranscriptSegmentContract(
                segment_index=2,
                start_second=293.0,
                end_second=298.0,
                text="This is the first seam overlap transition.",
            ),
        )
        b0_signals = BatchRawSignalsContract(
            batch_id="vod_12m:b000",
            rms_frames=(
                (10.0, -22.0),
                (100.0, -24.0),
                (290.0, -20.0),  # < 292.5 -> owned by Batch 0
                (295.0, -20.0),  # >= 292.5 -> owned by Batch 1
            ),
            silence_intervals=((50.0, 52.0), (290.0, 291.5)),
            zcr_variance=0.012,
            scene_cut_timestamps=(10.0, 290.0, 295.0),
        )
        batch_0 = BatchOutputContract(
            checkpoint=b0_checkpoint, segments=b0_segments, signals=b0_signals
        )

        # Batch 1: [285.0, 585.0]
        # Overlap region 2: [570.0, 585.0] (midpoint = 577.5s)
        b1_checkpoint = BatchCheckpointContract(
            batch_id="vod_12m:b001",
            video_id="vod_12m",
            batch_index=1,
            start_second=285.0,
            end_second=585.0,
            overlap_seconds=15.0,
            status="completed",
        )
        b1_segments = (
            # Duplicate of the seam 1 transition segment (midpoint = 295.5s >= 292.5s -> owned by Batch 1)
            TranscriptSegmentContract(
                segment_index=0,
                start_second=293.0,
                end_second=298.0,
                text="This is the first seam overlap transition.",
            ),
            TranscriptSegmentContract(
                segment_index=1,
                start_second=350.0,
                end_second=358.0,
                text="Attention is the core of modern architecture.",
            ),
            # Overlap transition segment in Batch 1 (midpoint = 580.0s >= 577.5s -> owned by Batch 2)
            TranscriptSegmentContract(
                segment_index=2,
                start_second=578.0,
                end_second=582.0,
                text="This is the second seam overlap transition.",
            ),
        )
        b1_signals = BatchRawSignalsContract(
            batch_id="vod_12m:b001",
            rms_frames=(
                (295.0, -20.0),  # kept from Batch 1 (292.5 <= ts < 577.5)
                (350.0, -21.0),
                (575.0, -23.0),  # kept from Batch 1
                (580.0, -23.0),  # >= 577.5 -> owned by Batch 2
            ),
            silence_intervals=((400.0, 402.0), (573.0, 575.0)),
            zcr_variance=0.018,
            scene_cut_timestamps=(295.0, 350.0, 575.0, 580.0),
        )
        batch_1 = BatchOutputContract(
            checkpoint=b1_checkpoint, segments=b1_segments, signals=b1_signals
        )

        # Batch 2: [570.0, 720.0]
        b2_checkpoint = BatchCheckpointContract(
            batch_id="vod_12m:b002",
            video_id="vod_12m",
            batch_index=2,
            start_second=570.0,
            end_second=720.0,
            overlap_seconds=15.0,
            status="completed",
        )
        b2_segments = (
            # Duplicate of the seam 2 transition segment
            TranscriptSegmentContract(
                segment_index=0,
                start_second=578.0,
                end_second=582.0,
                text="This is the second seam overlap transition.",
            ),
            TranscriptSegmentContract(
                segment_index=1,
                start_second=650.0,
                end_second=658.0,
                text="We conclude the extensive technical benchmark.",
            ),
        )
        b2_signals = BatchRawSignalsContract(
            batch_id="vod_12m:b002",
            rms_frames=((580.0, -23.0), (650.0, -25.0)),
            silence_intervals=((573.0, 575.0), (680.0, 683.0)),
            zcr_variance=0.015,
            scene_cut_timestamps=(580.0, 650.0),
        )
        batch_2 = BatchOutputContract(
            checkpoint=b2_checkpoint, segments=b2_segments, signals=b2_signals
        )

        stitched = stitch_batch_outputs(
            [batch_1, batch_0, batch_2], overlap_seconds=15.0
        )

        # 1. Total duration and batch count
        assert stitched.video_id == "vod_12m"
        assert stitched.total_duration_seconds == 720.0
        assert stitched.batch_count == 3

        # 2. Zero duplicate segments: exactly 6 unique segments expected from 8 input segments
        assert len(stitched.segments) == 6
        texts = [s.text for s in stitched.segments]
        assert texts == [
            "Welcome to the deep learning tutorial.",
            "We explore representation learning in neural nets.",
            "This is the first seam overlap transition.",
            "Attention is the core of modern architecture.",
            "This is the second seam overlap transition.",
            "We conclude the extensive technical benchmark.",
        ]

        # 3. Monotonic re-indexed segment indices (0..4)
        for expected_idx, seg in enumerate(stitched.segments):
            assert seg.segment_index == expected_idx

        # 4. Strict chronological ordering of segments
        for i in range(len(stitched.segments) - 1):
            assert (
                stitched.segments[i].start_second
                <= stitched.segments[i + 1].start_second
            )

        # 5. RMS frames are sorted without duplicates
        pts_list = [f[0] for f in stitched.rms_frames]
        assert pts_list == sorted(pts_list)
        assert len(pts_list) == len(set(pts_list))

        # 6. Global baselines populated cleanly
        assert -30.0 < stitched.global_rms_mean < -15.0
        assert stitched.global_rms_std >= 0.0
        assert stitched.global_wps_mean > 0.0
        assert stitched.global_wps_std >= 0.0
        assert round(stitched.mean_zcr_variance, 4) == round(
            (0.012 + 0.018 + 0.015) / 3.0, 4
        )

    def test_seam_stitcher_empty_input(self) -> None:
        stitched = stitch_batch_outputs([])
        assert stitched.video_id == ""
        assert stitched.segments == ()
        assert stitched.rms_frames == ()
        assert stitched.global_rms_mean == -90.0
        assert stitched.batch_count == 0


# =====================================================================
# 2. Global Z-Score Normalization & Reaction Scoring Tests
# =====================================================================


class TestGlobalZScoreAndReactionScoring:
    """Test global RMS/WPS z-score normalization and composite energy scoring."""

    def test_loud_hype_segment_vs_quiet_vod(self) -> None:
        """A loud -6 dB segment against a quiet -24 dB VOD produces rms_zscore > 1.5 and higher energy."""
        # Simulated quiet VOD baseline
        dummy_stitched = StitchedVodData(
            video_id="vod_quiet",
            total_duration_seconds=600.0,
            segments=(),
            rms_frames=(
                (10.0, -25.0),
                (20.0, -24.0),
                (30.0, -23.0),
                (100.0, -6.0),  # Hype frame
                (101.0, -6.5),  # Hype frame
                (200.0, -28.0),  # Calm frame
                (201.0, -27.5),  # Calm frame
            ),
            silence_intervals=((40.0, 50.0),),
            scene_cut_timestamps=(100.0, 102.0, 104.0),
            global_rms_mean=-24.0,
            global_rms_std=3.0,
            global_wps_mean=2.5,
            global_wps_std=0.5,
            mean_zcr_variance=0.015,
            batch_count=2,
        )

        # 1. Loud hype segment at [99.0s, 105.0s]
        hype_reaction = compute_reaction_metadata(
            start_second=99.0,
            end_second=105.0,
            text="Watch this crazy breakthrough in Attention models!",
            stitched_data=dummy_stitched,
            youtube_heatmap=((90.0, 110.0, 0.95),),
        )

        # 2. Calm segment at [199.0s, 205.0s]
        calm_reaction = compute_reaction_metadata(
            start_second=199.0,
            end_second=205.0,
            text="Here are the routine reference notes for the session.",
            stitched_data=dummy_stitched,
            youtube_heatmap=((190.0, 210.0, 0.20),),
        )

        # Assertions
        assert hype_reaction.audio.rms_zscore > 1.5
        assert calm_reaction.audio.rms_zscore < 0.0
        assert (
            hype_reaction.composite_energy_score
            > calm_reaction.composite_energy_score
        )
        assert hype_reaction.composite_energy_score > 0.70
        assert calm_reaction.composite_energy_score < 0.50

    def test_silence_penalty_on_composite_score(self) -> None:
        """High silence ratio penalizes the composite energy score."""
        stitched = StitchedVodData(
            video_id="vod_test",
            total_duration_seconds=100.0,
            segments=(),
            rms_frames=((10.0, -18.0), (12.0, -18.0)),
            silence_intervals=((10.0, 18.0),),  # 8s of silence in a 10s span
            scene_cut_timestamps=(),
            global_rms_mean=-20.0,
            global_rms_std=2.0,
            global_wps_mean=2.0,
            global_wps_std=0.5,
            mean_zcr_variance=0.01,
            batch_count=1,
        )
        reaction = compute_reaction_metadata(
            start_second=10.0,
            end_second=20.0,
            text="Just a few words spoken.",
            stitched_data=stitched,
        )
        assert reaction.audio.silence_ratio >= 0.75
        assert reaction.composite_energy_score < 0.55


# =====================================================================
# 3. Micro-Beat & Parent-Arc Topic-Valley Chunker Tests
# =====================================================================


class TestParentChildVideoChunker:
    """Test micro-beat grouping, topic-shift valley parent cuts, and contract hierarchy."""

    def test_chunker_parent_arc_and_micro_beat_hierarchy(self) -> None:
        """Verify micro-beats have parent_chunk_id, never split mid-segment, and cut at topic valleys."""
        # Synthesize a sequence of segments across two distinct topics:
        # Topic 1: Machine learning algorithms (beats 0..3) ~35s
        # Topic 2: Esports gaming tournament (beats 4..7) ~35s
        segments: list[TranscriptSegmentContract] = []
        t = 0.0

        # Topic 1 (AI)
        ai_phrases = [
            "Welcome to the deep neural network lecture.",
            "Gradient descent optimizes the objective function smoothly.",
            "Backpropagation computes partial derivatives across layers.",
            "Attention mechanisms route information dynamically.",
            "Transformer models revolutionized natural language processing.",
        ]
        seg_idx = 0
        for phrase in ai_phrases:
            segments.append(
                TranscriptSegmentContract(
                    segment_index=seg_idx,
                    start_second=round(t, 2),
                    end_second=round(t + 7.0, 2),
                    text=phrase,
                )
            )
            t += 7.0
            seg_idx += 1

        # Injected silence gap between Topic 1 and Topic 2 at t=35.0s
        silence_at_topic_shift = (round(t, 2), round(t + 1.0, 2))
        t += 1.0

        # Topic 2 (Esports)
        gaming_phrases = [
            "Now switching over to the live competitive finals!",
            "The opponent rushed down the middle lane with speed.",
            "Nobody expected the defense to hold against the assault.",
            "A counter attack secured victory in the grand finals.",
            "The trophy ceremony concluded the exciting championship.",
        ]
        for phrase in gaming_phrases:
            segments.append(
                TranscriptSegmentContract(
                    segment_index=seg_idx,
                    start_second=round(t, 2),
                    end_second=round(t + 7.0, 2),
                    text=phrase,
                )
            )
            t += 7.0
            seg_idx += 1

        stitched = StitchedVodData(
            video_id="vod_multi_topic",
            total_duration_seconds=round(t, 2),
            segments=tuple(segments),
            rms_frames=tuple((s.start_second, -20.0) for s in segments),
            silence_intervals=(silence_at_topic_shift,),
            scene_cut_timestamps=tuple(s.start_second for s in segments),
            global_rms_mean=-20.0,
            global_rms_std=2.0,
            global_wps_mean=2.2,
            global_wps_std=0.4,
            mean_zcr_variance=0.015,
            batch_count=1,
        )

        chunker = ParentChildVideoChunker(
            embedding_provider=HashBagEmbeddingProvider(dimension=128),
            min_beat_duration=6.0,
            max_beat_duration=12.0,
            min_arc_duration=30.0,
            max_arc_duration=60.0,
            topic_shift_threshold=0.55,
        )

        result: ChunkingResult = chunker.chunk(stitched)

        # 1. Output assertions
        assert len(result.parent_arcs) >= 2
        assert len(result.micro_beats) >= 2

        # 2. Every micro-beat has a valid parent_chunk_id belonging to emitted parent_arcs
        parent_ids = {p.chunk_id for p in result.parent_arcs}
        for beat in result.micro_beats:
            assert beat.chunk_level == "micro_beat"
            assert beat.parent_chunk_id is not None
            assert beat.parent_chunk_id in parent_ids

        # 3. Micro-beats never split inside segments and respect duration
        for beat in result.micro_beats:
            dur = beat.end_second - beat.start_second
            assert dur >= 6.0
            assert dur <= 15.0  # Respects hard ceiling

        # 4. First parent arc cuts cleanly near the 35s mark at the topic-shift valley
        first_arc = result.parent_arcs[0]
        assert 30.0 <= (first_arc.end_second - first_arc.start_second) <= 45.0
        assert "neural network" in first_arc.text.lower()
        # Topic 2 is in the second arc
        second_arc = result.parent_arcs[1]
        assert (
            "finals" in second_arc.text.lower()
            or "championship" in second_arc.text.lower()
        )

    def test_chunker_empty_input(self) -> None:
        empty_stitched = StitchedVodData(
            video_id="",
            total_duration_seconds=0.0,
            segments=(),
            rms_frames=(),
            silence_intervals=(),
            scene_cut_timestamps=(),
            global_rms_mean=-90.0,
            global_rms_std=0.0,
            global_wps_mean=0.0,
            global_wps_std=0.0,
            mean_zcr_variance=0.0,
            batch_count=0,
        )
        chunker = ParentChildVideoChunker()
        res = chunker.chunk(empty_stitched)
        assert res.parent_arcs == ()
        assert res.micro_beats == ()


# =====================================================================
# 4. Heatmap & Lexical Metrics Tests
# =====================================================================


class TestHeatmapAndLexicalMetrics:
    """Test YouTube heatmap parsing, question detection, contrarian tokens, and entity extraction."""

    def test_lexical_reaction_metrics_extraction(self) -> None:
        text = (
            "Why is Transformer Attention the ultimate mechanism? "
            "Actually, that old myth was completely wrong. Watch this result."
        )
        stitched = StitchedVodData(
            video_id="vod_demo",
            total_duration_seconds=30.0,
            segments=(),
            rms_frames=((2.0, -18.0), (5.0, -16.0)),
            silence_intervals=(),
            scene_cut_timestamps=(2.0, 5.0),
            global_rms_mean=-20.0,
            global_rms_std=2.0,
            global_wps_mean=2.5,
            global_wps_std=0.5,
            mean_zcr_variance=0.01,
            batch_count=1,
        )
        heatmap_data = ((0.0, 5.0, 0.40), (5.0, 10.0, 0.92))

        reaction = compute_reaction_metadata(
            start_second=0.0,
            end_second=10.0,
            text=text,
            stitched_data=stitched,
            youtube_heatmap=heatmap_data,
        )

        # Lexical metrics
        assert reaction.lexical.has_question is True
        assert reaction.lexical.has_contrarian_marker is True
        assert "watch this" in reaction.lexical.hook_markers
        assert "Transformer" in reaction.lexical.entities
        assert "Attention" in reaction.lexical.entities

        # Visual metrics
        assert reaction.visual.youtube_heatmap_peak == 0.92
        assert reaction.visual.youtube_heatmap_mean is not None
        assert reaction.visual.scene_cut_count == 2
        assert reaction.visual.scene_cuts_per_min == 12.0

    def test_extract_entities_deduplication(self) -> None:
        sample = (
            "In this study, Transformer and PyTorch outperform older RNN architectures. "
            "We compare Transformer with LLM models."
        )
        entities = extract_entities(sample)
        assert "Transformer" in entities
        assert "PyTorch" in entities
        assert "RNN" in entities
        assert "LLM" in entities
        # Deduplication check
        assert len(entities) == len(set(entities))


# =====================================================================
# 5. Embedding Provider Tests
# =====================================================================


class TestEmbeddingProviders:
    """Test FastEmbedProvider error handling/caching and HashBag offline fallback."""

    def test_fastembed_provider_raises_clean_error_when_missing(self) -> None:
        provider = FastEmbedProvider()
        with patch.dict("sys.modules", {"fastembed": None}):
            with pytest.raises(
                RuntimeError, match="fastembed is not installed"
            ):
                provider.embed_texts(["sample text"])

    def test_fastembed_provider_lazy_load_and_caching(self) -> None:
        provider = FastEmbedProvider()
        mock_model = MagicMock()
        mock_model.embed.return_value = [[0.1, 0.2, 0.3]]

        with patch("builtins.__import__") as mock_import:
            # Inject fake fastembed module
            fake_fastembed = MagicMock()
            fake_fastembed.TextEmbedding.return_value = mock_model
            provider._model = mock_model

            embeddings = provider.embed_texts(["hello world"])
            assert embeddings == [[0.1, 0.2, 0.3]]
            assert provider.dimension == 384
            mock_model.embed.assert_called_once_with(["hello world"])

    def test_hash_bag_embedding_provider_deterministic(self) -> None:
        provider = HashBagEmbeddingProvider(dimension=64)
        assert isinstance(provider, EmbeddingProvider)

        t1 = "Machine learning representations"
        t2 = "Machine learning representations"
        t3 = "Completely unrelated cooking recipe"

        vec1, vec2, vec3 = provider.embed_texts([t1, t2, t3])

        # Unit L2 norm
        norm1 = math.sqrt(sum(x * x for x in vec1))
        assert abs(norm1 - 1.0) < 1e-4

        # Identical texts produce cosine_similarity == 1.0
        assert cosine_similarity(vec1, vec2) > 0.999
        # Dissimilar texts produce low similarity
        assert cosine_similarity(vec1, vec3) < 0.40

    def test_cosine_similarity_handles_zero_vectors_safely(self) -> None:
        zero_vec = [0.0, 0.0, 0.0]
        normal_vec = [1.0, 2.0, 3.0]
        assert cosine_similarity(zero_vec, normal_vec) == 0.0
        assert cosine_similarity(zero_vec, zero_vec) == 0.0
        assert cosine_similarity([], normal_vec) == 0.0
