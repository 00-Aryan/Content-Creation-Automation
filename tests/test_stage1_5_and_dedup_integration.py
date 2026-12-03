"""Integration tests for Stage 1.5 Research & Query Expansion + Pre-Stage-3 Semantic Deduplication."""

from pathlib import Path

import pytest

from content_creation.application.context import ApplicationContext
from content_creation.application.deduplication_service import DeduplicationService
from content_creation.application.research_service import ResearchService
from content_creation.contracts.deduplication import DeduplicatedTopicContract
from content_creation.contracts.evidence import EvidenceBundleContract
from content_creation.contracts.score import RubricBreakdown, TopicScoreContract
from content_creation.contracts.topic import TopicItemContract
from content_creation.research.arxiv_client import ArXivClient, ArXivMetadata
from content_creation.research.extractor import ArticleExtractor, ExtractedArticle
from content_creation.research.research_engine import ResearchEngine
from content_creation.research.search_adapter import MockSearchAdapter, SearchResult
from content_creation.shared.enums import TopicCategory
from scripts.check_lane_boundaries import check_boundaries


def make_topic(
    topic_id: str,
    title: str,
    url: str,
    source: str = "rss",
    raw_text: str = "Detailed technical explanation.",
) -> TopicItemContract:
    return TopicItemContract(
        id=topic_id,
        title=title,
        url=url,
        source=source,
        published_at="2026-11-20T10:00:00Z",
        author="Author",
        raw_text=raw_text,
        excerpt="Summary",
        category=TopicCategory.PAPER,
        topic_tags=["ml"],
        source_type="rss",
    )


def test_lane_boundary_compliance():
    """Verify scripts/check_lane_boundaries.py passes with 0 violations across the codebase."""
    violations = check_boundaries()
    assert violations == [], f"Lane boundary violations detected: {violations}"


def test_end_to_end_stage1_5_research_and_pre_stage_3_deduplication(tmp_path):
    """End-to-end test combining teaser research enrichment and multi-feed deduplication."""
    # 1. Setup mock environment and storage
    from content_creation.storage.local import LocalStorage

    storage = LocalStorage(tmp_path)

    # 2. Candidate Topics:
    # - Topic A (TechCrunch): Duplicate 1 of MoE paper
    # - Topic B (ArXiv teaser): Duplicate 2 of MoE paper (thin text < 100 chars!)
    # - Topic C (VentureBeat): Completely distinct RAG article
    topic_a = make_topic(
        topic_id="top_tc_moe",
        title="DeepSeek Launches V3 Mixture of Experts Architecture with 671B Parameters",
        url="https://techcrunch.com/deepseek-v3-moe",
        source="techcrunch",
        raw_text="TechCrunch overview of DeepSeek V3 open weights 671B Mixture of Experts model release.",
    )
    topic_b_teaser = make_topic(
        topic_id="top_arxiv_moe",
        title="DeepSeek-V3 Technical Report",
        url="https://arxiv.org/abs/2412.00002",
        source="arxiv",
        raw_text="Short RSS teaser.",  # Thin text: only 17 chars
    )
    topic_c_distinct = make_topic(
        topic_id="top_rag_distinct",
        title="Scalable Graph Retrieval Augmented Generation for Enterprise Systems",
        url="https://venturebeat.com/ai/graph-rag-enterprise",
        source="venturebeat",
        raw_text="Comprehensive exploration of knowledge graph retrieval pipelines for high-precision question answering.",
    )

    # Mock arXiv client providing rich technical abstract for Topic B
    class StubArXivClient(ArXivClient):
        def lookup(self, arxiv_id_or_url: str):
            if "2412.00002" in arxiv_id_or_url:
                return ArXivMetadata(
                    arxiv_id="2412.00002",
                    title="DeepSeek-V3 Technical Report: Architecture and Optimization",
                    abstract="We introduce DeepSeek-V3, a strong Mixture-of-Experts language model with 671B total parameters and Multi-Head Latent Attention.",
                    authors=["DeepSeek AI Team"],
                    entry_url="https://arxiv.org/abs/2412.00002",
                )
            return None

    mock_search = MockSearchAdapter(
        mock_results={
            "github": [
                SearchResult(
                    title="GitHub DeepSeek-V3",
                    url="https://github.com/deepseek-ai/DeepSeek-V3",
                    snippet="Official code release and weights.",
                )
            ]
        }
    )

    research_engine = ResearchEngine(
        arxiv_client=StubArXivClient(),
        search_adapter=mock_search,
    )
    research_service = ResearchService(research_engine)

    # 3. Stage 1.5: Enrich Topic B (the thin teaser)
    bundle_b = research_service.enrich_topic(topic_b_teaser)
    assert bundle_b.is_enriched is True
    assert bundle_b.get_evidence("ev_arxiv_2412.00002") is not None

    # Save to storage and verify persistence
    storage.save_evidence_bundle(bundle_b)
    loaded_bundle = storage.get_evidence_bundle("top_arxiv_moe")
    assert loaded_bundle is not None
    assert loaded_bundle.topic_id == "top_arxiv_moe"

    # Enrich thin topic: produces a rich TopicItemContract (length >= 100)
    enriched_topic_b = research_service.enrich_thin_topic(topic_b_teaser, bundle_b)
    assert len(enriched_topic_b.raw_text) >= 100
    assert "671B total parameters" in enriched_topic_b.raw_text

    # 4. Pre-Stage-3 Semantic Deduplication:
    # Deduplicate candidate topics [topic_a, enriched_topic_b, topic_c_distinct]
    scores = {
        "top_tc_moe": TopicScoreContract(
            topic_id="top_tc_moe",
            composite_score=75.0,
            sub_scores=RubricBreakdown(student_usefulness=75.0),
        ),
        "top_arxiv_moe": TopicScoreContract(
            topic_id="top_arxiv_moe",
            composite_score=95.0,  # ArXiv paper scores higher than news blog
            sub_scores=RubricBreakdown(student_usefulness=95.0),
        ),
        "top_rag_distinct": TopicScoreContract(
            topic_id="top_rag_distinct",
            composite_score=80.0,
            sub_scores=RubricBreakdown(student_usefulness=80.0),
        ),
    }

    dedup_service = DeduplicationService()
    clusters = dedup_service.deduplicate_topics(
        topics=[topic_a, enriched_topic_b, topic_c_distinct],
        scores=scores,
        threshold=0.45,
    )

    # 3 items merged into 2 clusters
    assert len(clusters) == 2

    # Verify MoE cluster merged topic_a and enriched_topic_b
    moe_cluster = next(
        (c for c in clusters if "moe" in c.canonical_topic_id.lower()), None
    )
    assert moe_cluster is not None
    assert moe_cluster.cluster_size == 2
    # Because top_arxiv_moe had higher composite score (95 vs 75), it was promoted to canonical
    assert moe_cluster.canonical_topic_id == "top_arxiv_moe"
    assert len(moe_cluster.merged_sources) == 1
    assert moe_cluster.merged_sources[0].topic_id == "top_tc_moe"
    assert moe_cluster.merged_sources[0].url == "https://techcrunch.com/deepseek-v3-moe"

    # Distinct cluster
    distinct_cluster = next(
        (c for c in clusters if "rag" in c.canonical_topic_id.lower()), None
    )
    assert distinct_cluster is not None
    assert distinct_cluster.cluster_size == 1
    assert len(distinct_cluster.merged_sources) == 0

    # 5. Check citation formatting for downstream synthesis
    citation_block = bundle_b.to_citation_context()
    assert "[ev_arxiv_2412.00002]" in citation_block
    assert "Cite using [evidence_id]" in citation_block
