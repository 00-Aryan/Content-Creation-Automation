"""Topic item contract representing an immutable ingested topic."""

from typing import List, Optional

from pydantic import Field

from content_creation.contracts.base import BaseContract
from content_creation.shared.enums import TopicCategory


class TopicItemContract(BaseContract):
    """Canonical TopicItem contract (Stage 1 Ingestion -> Stage 2 Scoring).

    Immutable representation of an ingested topic source item.
    """

    schema_id: str = "contract:topic_item"
    id: str = Field(..., description="Deterministic SHA-256 hash of source URL")
    title: str = Field(..., min_length=3, description="Clean topic title")
    url: str = Field(..., description="Canonical source URL")
    source: str = Field(
        ..., description="Origin source identifier (e.g. 'arxiv', 'openai_blog')"
    )
    published_at: str = Field(
        default="unknown", description="ISO-8601 publication timestamp or 'unknown'"
    )
    author: Optional[str] = Field(
        default="unknown", description="Author attribution if available"
    )
    raw_text: str = Field(
        ..., min_length=1, description="Full extracted text or excerpt"
    )
    excerpt: Optional[str] = Field(
        default="unknown", description="Brief source summary teaser"
    )
    category: TopicCategory = Field(
        default=TopicCategory.UNKNOWN, description="Domain topic category"
    )
    topic_tags: List[str] = Field(
        default_factory=list, description="Extracted category tags"
    )
    source_type: str = Field(default="rss", description="Source ingestion protocol")

    @classmethod
    def from_topic_item(cls, item: object) -> "TopicItemContract":
        """Convert a domain TopicItem into an immutable TopicItemContract."""
        return cls(
            id=getattr(item, "id"),
            title=getattr(item, "title"),
            url=getattr(item, "url"),
            source=getattr(item, "source"),
            published_at=getattr(item, "published_at", "unknown"),
            author=getattr(item, "author", "unknown"),
            raw_text=getattr(item, "raw_text", ""),
            excerpt=getattr(item, "excerpt", "unknown"),
            category=getattr(item, "category", TopicCategory.UNKNOWN),
            topic_tags=list(getattr(item, "topic_tags", [])),
            source_type=getattr(
                item,
                "source_type",
                getattr(getattr(item, "metadata", None), "source_type", "rss") or "rss",
            ),
        )
