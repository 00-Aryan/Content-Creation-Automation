"""Deduplication contracts for pre-Stage-3 multi-feed clustering and source traceability."""

from typing import Any, Dict, List, Optional

from pydantic import Field

from content_creation.contracts.base import BaseContract
from content_creation.contracts.topic import TopicItemContract


class MergedSourceRefContract(BaseContract):
    """Immutable provenance record of an upstream source merged during deduplication."""

    schema_id: str = "contract:merged_source_ref"
    topic_id: str = Field(..., description="Original TopicItem identifier")
    url: str = Field(..., description="Original source URL")
    title: str = Field(..., description="Original story title")
    source: str = Field(
        ..., description="Source identifier (e.g. 'techcrunch', 'hackernews', 'arxiv')"
    )
    similarity_score: float = Field(
        ..., ge=0.0, le=1.0, description="Similarity score against canonical item"
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict, description="Source metadata"
    )


class DeduplicatedTopicContract(BaseContract):
    """Canonical representative topic carrying full provenance of merged duplicates.

    Guarantees upstream TopicItemContract instances are never mutated in place.
    """

    schema_id: str = "contract:deduplicated_topic"
    canonical_topic_id: str = Field(..., description="Canonical TopicItem identifier")
    canonical_topic: TopicItemContract = Field(
        ..., description="Immutable representative topic contract"
    )
    merged_sources: List[MergedSourceRefContract] = Field(
        default_factory=list,
        description="All merged duplicate source references (excluding canonical if cluster_size > 1)",
    )
    cluster_size: int = Field(
        default=1,
        ge=1,
        description="Total number of merged stories covering this event",
    )
    dedup_method: str = Field(
        default="lexical",
        description="Deduplication strategy used ('embedding' or 'lexical')",
    )
