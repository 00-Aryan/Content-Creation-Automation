"""Semantic deduplicator for merging duplicate multi-feed stories prior to Stage 3."""

import logging
from typing import Any, Dict, List, Optional

from content_creation.contracts.deduplication import (
    DeduplicatedTopicContract,
    MergedSourceRefContract,
)
from content_creation.contracts.score import TopicScoreContract
from content_creation.contracts.topic import TopicItemContract
from content_creation.deduplication.similarity import SimilarityEngine

logger = logging.getLogger(__name__)


class SemanticDeduplicator:
    """Pre-Stage-3 deduplication pass to cluster duplicate multi-feed stories."""

    def __init__(
        self,
        similarity_engine: Optional[SimilarityEngine] = None,
        similarity_threshold: float = 0.45,
    ) -> None:
        self.similarity_engine = similarity_engine or SimilarityEngine()
        self.similarity_threshold = similarity_threshold

    def _extract_topic_text(self, topic: TopicItemContract) -> str:
        """Extract representative text for topic similarity comparison."""
        parts = [topic.title]
        if topic.excerpt and topic.excerpt != "unknown":
            parts.append(topic.excerpt)
        if topic.raw_text:
            parts.append(topic.raw_text[:300])
        return " ".join(parts)

    def deduplicate_topics(
        self,
        topics: List[TopicItemContract],
        scores: Optional[Dict[str, TopicScoreContract]] = None,
        threshold: Optional[float] = None,
    ) -> List[DeduplicatedTopicContract]:
        """Cluster duplicate topics and return canonical representatives with merged source provenance.

        Guarantees upstream TopicItemContract instances are never mutated in place.
        """
        if not topics:
            return []

        cutoff = threshold if threshold is not None else self.similarity_threshold
        scores_map = scores or {}

        # Clusters hold: {
        #   "canonical": TopicItemContract,
        #   "canonical_score": float,
        #   "merged": List[MergedSourceRefContract],
        #   "method": str
        # }
        clusters: List[Dict[str, Any]] = []

        for topic in topics:
            topic_text = self._extract_topic_text(topic)
            topic_score_contract = scores_map.get(topic.id)
            topic_score = (
                topic_score_contract.composite_score if topic_score_contract else 0.0
            )

            best_cluster_idx: Optional[int] = None
            highest_sim = 0.0

            for idx, cluster in enumerate(clusters):
                canonical: TopicItemContract = cluster["canonical"]
                canonical_text = self._extract_topic_text(canonical)

                sim_title = self.similarity_engine.compute_similarity(
                    topic.title,
                    canonical.title,
                    url_a=topic.url,
                    url_b=canonical.url,
                )
                sim_text = self.similarity_engine.compute_similarity(
                    topic_text,
                    canonical_text,
                    url_a=topic.url,
                    url_b=canonical.url,
                )
                sim = max(sim_title, sim_text)

                if sim >= cutoff and sim > highest_sim:
                    highest_sim = sim
                    best_cluster_idx = idx

            if best_cluster_idx is not None:
                # Merge into existing cluster
                cluster = clusters[best_cluster_idx]
                canonical = cluster["canonical"]
                canonical_score: float = cluster["canonical_score"]

                # If this new topic has higher priority/composite score or significantly longer text,
                # swap canonical to ensure highest-signal representation
                should_promote = False
                if topic_score > canonical_score:
                    should_promote = True
                elif topic_score == canonical_score:
                    # Tiebreak by raw_text richness
                    if len(topic.raw_text or "") > len(canonical.raw_text or ""):
                        should_promote = True

                if should_promote:
                    # Demote old canonical into merged_sources
                    demoted_ref = MergedSourceRefContract(
                        topic_id=canonical.id,
                        url=canonical.url,
                        title=canonical.title,
                        source=canonical.source,
                        similarity_score=round(highest_sim, 4),
                        metadata={
                            "category": (
                                canonical.category.value
                                if hasattr(canonical.category, "value")
                                else str(canonical.category)
                            )
                        },
                    )
                    cluster["merged"].append(demoted_ref)
                    cluster["canonical"] = topic
                    cluster["canonical_score"] = topic_score
                else:
                    # Add current topic as merged source
                    merged_ref = MergedSourceRefContract(
                        topic_id=topic.id,
                        url=topic.url,
                        title=topic.title,
                        source=topic.source,
                        similarity_score=round(highest_sim, 4),
                        metadata={
                            "category": (
                                topic.category.value
                                if hasattr(topic.category, "value")
                                else str(topic.category)
                            )
                        },
                    )
                    cluster["merged"].append(merged_ref)
            else:
                # Start new cluster
                clusters.append(
                    {
                        "canonical": topic,
                        "canonical_score": topic_score,
                        "merged": [],
                        "method": (
                            "embedding"
                            if getattr(self.similarity_engine, "_embedder", None)
                            else "lexical"
                        ),
                    }
                )

        # Build immutable DeduplicatedTopicContract objects
        result: List[DeduplicatedTopicContract] = []
        for cluster in clusters:
            canon: TopicItemContract = cluster["canonical"]
            merged_list: List[MergedSourceRefContract] = cluster["merged"]
            result.append(
                DeduplicatedTopicContract(
                    canonical_topic_id=canon.id,
                    canonical_topic=canon,
                    merged_sources=merged_list,
                    cluster_size=1 + len(merged_list),
                    dedup_method=cluster["method"],
                )
            )

        return result

    def deduplicate_scored_items(
        self,
        items: List[Any],
        threshold: Optional[float] = None,
    ) -> List[Any]:
        """Convenience method to deduplicate ScoredTopicItem models in-place before Stage 3.

        Preserves the highest priority score item per cluster and records merged URLs.
        """
        if not items:
            return []

        cutoff = threshold if threshold is not None else self.similarity_threshold
        canonical_items: List[Any] = []

        for item in items:
            item_text = f"{getattr(item, 'title', '')} {getattr(item, 'excerpt', '')} {getattr(item, 'raw_text', '')[:300]}"
            item_url = getattr(item, "url", None)

            matched = False
            for c_idx, c_item in enumerate(canonical_items):
                c_text = f"{getattr(c_item, 'title', '')} {getattr(c_item, 'excerpt', '')} {getattr(c_item, 'raw_text', '')[:300]}"
                c_url = getattr(c_item, "url", None)

                sim_title = self.similarity_engine.compute_similarity(
                    getattr(item, "title", ""),
                    getattr(c_item, "title", ""),
                    url_a=item_url,
                    url_b=c_url,
                )
                sim_text = self.similarity_engine.compute_similarity(
                    item_text,
                    c_text,
                    url_a=item_url,
                    url_b=c_url,
                )
                sim = max(sim_title, sim_text)

                if sim >= cutoff:
                    matched = True
                    # Record merged source in item metadata if present
                    if hasattr(c_item, "metadata") and c_item.metadata is not None:
                        meta = getattr(c_item, "metadata")
                        merged_urls = getattr(meta, "merged_urls", None)
                        if merged_urls is None:
                            if isinstance(meta, dict):
                                meta.setdefault("merged_urls", []).append(item_url)
                            else:
                                try:
                                    setattr(meta, "merged_urls", [item_url])
                                except Exception:
                                    pass
                        elif isinstance(merged_urls, list):
                            merged_urls.append(item_url)
                    break

            if not matched:
                canonical_items.append(item)

        return canonical_items
