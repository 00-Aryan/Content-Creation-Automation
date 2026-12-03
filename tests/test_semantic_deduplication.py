"""Tests for Pre-Stage-3 Semantic Deduplication and Similarity Engine."""

import pytest

from content_creation.contracts.deduplication import (
    DeduplicatedTopicContract,
    MergedSourceRefContract,
)
from content_creation.contracts.score import RubricBreakdown, TopicScoreContract
from content_creation.contracts.topic import TopicItemContract
from content_creation.deduplication.deduplicator import SemanticDeduplicator
from content_creation.deduplication.similarity import SimilarityEngine
from content_creation.models.topic import ScoredTopicItem, TopicMetadata, TopicStatus
from content_creation.shared.enums import TopicCategory


def make_topic(
    topic_id: str,
    title: str,
    url: str,
    source: str = "rss",
    raw_text: str = "Sample raw text describing the paper or release.",
    excerpt: str = "Teaser summary of the topic.",
) -> TopicItemContract:
    return TopicItemContract(
        id=topic_id,
        title=title,
        url=url,
        source=source,
        published_at="2026-11-20T10:00:00Z",
        author="Research Team",
        raw_text=raw_text,
        excerpt=excerpt,
        category=TopicCategory.PAPER,
        topic_tags=["ml", "deepseek"],
        source_type="rss",
    )


def test_similarity_engine_lexical_fallback_and_url_canonicalization():
    """Verify SimilarityEngine lexical similarity and URL canonicalization."""
    engine = SimilarityEngine(enable_embeddings=False)

    # 1. URL Canonicalization (arXiv abs vs pdf)
    url_1 = "https://arxiv.org/abs/2405.12345"
    url_2 = "https://arxiv.org/pdf/2405.12345.pdf"
    sim_urls = engine.compute_similarity("Title A", "Title B", url_a=url_1, url_b=url_2)
    assert sim_urls == 1.0

    # 2. High lexical overlap (same underlying event covered by different outlets)
    text_techcrunch = "DeepSeek releases V3 open source model with 671B parameters and MoE architecture"
    text_hackernews = (
        "DeepSeek-V3 Open Source 671B MoE Language Model Architecture Released"
    )
    sim_high = engine.compute_similarity(text_techcrunch, text_hackernews)
    assert sim_high >= 0.65

    # 3. Completely distinct topics
    text_unrelated = (
        "Quantum Computing Breakthrough in Superconducting Qubits at Low Temperatures"
    )
    sim_low = engine.compute_similarity(text_techcrunch, text_unrelated)
    assert sim_low < 0.20

    # 4. Deterministic: running twice yields identical value
    assert engine.compute_similarity(text_techcrunch, text_hackernews) == sim_high


def test_similarity_engine_embedding_graceful_fallback(monkeypatch):
    """Verify that when fastembed throws an exception, engine gracefully falls back to lexical."""
    engine = SimilarityEngine(enable_embeddings=True)
    # Simulate embedding failure
    monkeypatch.setattr(engine, "_get_embedder", lambda: None)

    sim = engine.compute_similarity("DeepSeek V3 Released", "DeepSeek-V3 Model Release")
    assert sim >= 0.50


def test_semantic_deduplication_merges_near_duplicates_with_full_provenance():
    """Verify near-duplicate multi-feed stories merge into one canonical candidate without losing source provenance."""
    # Three feeds reporting the exact same paper/model release
    topic_arxiv = make_topic(
        topic_id="id_arxiv_deepseek",
        title="DeepSeek-V3 Technical Report: Architecture and Optimization",
        url="https://arxiv.org/abs/2412.00001",
        source="arxiv",
        raw_text="Full arXiv technical report on DeepSeek-V3 671B parameter Mixture of Experts model.",
    )
    topic_venturebeat = make_topic(
        topic_id="id_vb_deepseek",
        title="DeepSeek-V3 Open Source Architecture Unveiled with 671B Parameters",
        url="https://venturebeat.com/ai/deepseek-v3-open-source-architecture/",
        source="venturebeat",
        raw_text="VentureBeat reports on DeepSeek-V3 open source model with 671B parameters.",
    )
    topic_hackernews = make_topic(
        topic_id="id_hn_deepseek",
        title="DeepSeek-V3 Technical Architecture and 671B Model Details",
        url="https://news.ycombinator.com/item?id=42000000",
        source="hackernews",
        raw_text="HackerNews discussion on DeepSeek-V3 technical architecture and MoE.",
    )

    # One completely distinct paper
    topic_distinct = make_topic(
        topic_id="id_distinct_rag",
        title="GraphRAG: Knowledge Graph Retrieval Augmented Generation for Complex Reasoning",
        url="https://arxiv.org/abs/2404.09999",
        source="arxiv",
        raw_text="GraphRAG integrates knowledge graphs with vector retrieval for multi-hop reasoning.",
    )

    topics = [topic_arxiv, topic_venturebeat, topic_hackernews, topic_distinct]

    deduplicator = SemanticDeduplicator(similarity_threshold=0.45)
    deduped = deduplicator.deduplicate_topics(topics)

    # 4 inputs should become 2 clusters
    assert len(deduped) == 2

    # Cluster 1: DeepSeek merged
    deepseek_cluster = next(
        (d for d in deduped if "deepseek" in d.canonical_topic_id.lower()), None
    )
    assert deepseek_cluster is not None
    assert deepseek_cluster.cluster_size == 3
    assert len(deepseek_cluster.merged_sources) == 2

    # Verify provenance of merged sources
    merged_ids = {m.topic_id for m in deepseek_cluster.merged_sources}
    assert "id_vb_deepseek" in merged_ids
    assert "id_hn_deepseek" in merged_ids
    for ref in deepseek_cluster.merged_sources:
        assert ref.url.startswith("http")
        assert ref.similarity_score >= 0.45
        assert ref.source in {"venturebeat", "hackernews"}

    # Cluster 2: Distinct RAG paper
    rag_cluster = next(
        (d for d in deduped if "rag" in d.canonical_topic_id.lower()), None
    )
    assert rag_cluster is not None
    assert rag_cluster.cluster_size == 1
    assert len(rag_cluster.merged_sources) == 0


def test_semantic_deduplication_preserves_topic_item_immutability():
    """Verify upstream TopicItemContract instances are never mutated in place."""
    t1 = make_topic(
        "t1", "Llama 3.3 70B Release", "https://ai.meta.com/blog/llama-3-3/"
    )
    t2 = make_topic(
        "t2", "Meta Releases Llama 3.3 70B Model", "https://techcrunch.com/llama-3-3/"
    )

    # Keep snapshots of attributes
    t1_dict = t1.model_dump()
    t2_dict = t2.model_dump()

    deduplicator = SemanticDeduplicator(similarity_threshold=0.50)
    clusters = deduplicator.deduplicate_topics([t1, t2])

    assert len(clusters) == 1
    # Check that t1 and t2 instances were not altered
    assert t1.model_dump() == t1_dict
    assert t2.model_dump() == t2_dict
    assert isinstance(clusters[0], DeduplicatedTopicContract)
    assert clusters[0].canonical_topic.id == t1.id


def test_semantic_deduplication_promotes_higher_scoring_topic():
    """Verify that when a duplicate has a higher priority score, it is promoted to canonical."""
    t_low = make_topic(
        "t_low", "Gemini 2.0 Flash Announcement", "https://blog.google/gemini-2-0/"
    )
    t_high = make_topic(
        "t_high",
        "Google Announces Gemini 2.0 Flash with Ultra-Fast Inference",
        "https://deepmind.google/gemini-2-0/",
    )

    scores = {
        "t_low": TopicScoreContract(
            topic_id="t_low",
            composite_score=50.0,
            sub_scores=RubricBreakdown(student_usefulness=50.0),
        ),
        "t_high": TopicScoreContract(
            topic_id="t_high",
            composite_score=92.0,
            sub_scores=RubricBreakdown(student_usefulness=92.0),
        ),
    }

    deduplicator = SemanticDeduplicator(similarity_threshold=0.50)
    # Feed t_low first, then t_high
    clusters = deduplicator.deduplicate_topics([t_low, t_high], scores=scores)

    assert len(clusters) == 1
    # Canonical topic should be t_high because composite_score 92.0 > 50.0
    assert clusters[0].canonical_topic_id == "t_high"
    assert len(clusters[0].merged_sources) == 1
    assert clusters[0].merged_sources[0].topic_id == "t_low"


def test_deduplicate_scored_items_preserves_merged_urls():
    """Verify deduplicate_scored_items merges domain ScoredTopicItem models and records merged_urls."""
    item_1 = ScoredTopicItem(
        id="item_1",
        title="Qwen 2.5 Coder 32B Open Weights Released",
        url="https://qwenlm.github.io/blog/qwen2.5-coder/",
        source="qwen",
        published_at="2026-11-01T00:00:00Z",
        author="Qwen Team",
        raw_text="Qwen 2.5 Coder 32B matches larger models on code generation benchmarks.",
        excerpt="32B open code model.",
        category=TopicCategory.RELEASE,
        topic_tags=["code", "qwen"],
        status=TopicStatus.SCORED,
        priority_score=85.0,
        quality_score=85.0,
        metadata=TopicMetadata(rationale="High usefulness"),
    )
    item_2 = ScoredTopicItem(
        id="item_2",
        title="Qwen 2.5 Coder: Open Source 32B Model for Programming",
        url="https://news.ycombinator.com/item?id=41800000",
        source="hackernews",
        published_at="2026-11-01T01:00:00Z",
        author="HN User",
        raw_text="HackerNews post about Qwen 2.5 Coder 32B open weights model.",
        excerpt="Discussion on Qwen 2.5 Coder.",
        category=TopicCategory.RELEASE,
        topic_tags=["code", "qwen"],
        status=TopicStatus.SCORED,
        priority_score=80.0,
        quality_score=80.0,
        metadata=TopicMetadata(rationale="Duplicate discussion"),
    )

    deduplicator = SemanticDeduplicator(similarity_threshold=0.50)
    results = deduplicator.deduplicate_scored_items([item_1, item_2])

    assert len(results) == 1
    assert results[0].id == "item_1"
    # Merged URLs recorded in metadata
    assert item_2.url in getattr(results[0].metadata, "merged_urls", [])
