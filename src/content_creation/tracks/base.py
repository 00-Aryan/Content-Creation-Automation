"""Base abstractions, data models, and contracts for Tracks and Production Topics."""

import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

TopicQueueStatus = Literal["draft", "pinned", "in_progress", "completed", "rejected"]
TrackStatus = Literal["active", "coming_soon", "deferred"]


class TrackMetadata(BaseModel):
    """Metadata describing a content track plugin."""

    id: str = Field(description="Unique track identifier e.g. 'education', 'gaming'")
    name: str = Field(
        description="Human-readable track name e.g. 'Education', 'Gaming'"
    )
    description: str = Field(
        description="Summary of the track's content domain and target audience"
    )
    status: TrackStatus = Field(
        default="active", description="Availability status of the track"
    )
    version: str = Field(
        default="1.0.0", description="Semantic version of the track plugin"
    )
    default_mode: str = Field(
        default="manual", description="Default input mode e.g. 'manual', 'rss'"
    )
    supported_modes: list[str] = Field(
        default_factory=lambda: ["manual"],
        description="List of supported input modes for this track",
    )
    output_formats: list[str] = Field(
        default_factory=lambda: ["script", "cue_sheet", "viral_reel_json"],
        description="Supported output formats",
    )


class ProductionTopic(BaseModel):
    """Normalized topic model for the Phase 3 production queue.

    Internal UUIDs are preserved for SQLite/disk, while human-facing display strings
    follow the standard pattern: [Track] Title (Date).
    """

    id: str = Field(
        default_factory=lambda: uuid.uuid4().hex, description="Internal unique topic ID"
    )
    title: str = Field(description="Clean, normalized topic headline")
    track_id: str = Field(default="education", description="Target track identifier")
    source_type: str = Field(
        default="manual", description="Source ingestion type e.g. 'manual', 'rss'"
    )
    raw_context: str = Field(
        default="", description="Freeform context, notes, bullets, or source URL"
    )
    tags: list[str] = Field(default_factory=list, description="Categorization tags")
    status: TopicQueueStatus = Field(
        default="draft", description="Queue status: draft, pinned, in_progress, etc."
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Topic creation UTC timestamp",
    )
    pinned_at: datetime | None = Field(
        default=None, description="Timestamp when topic was pinned"
    )

    @property
    def display_label(self) -> str:
        """Human-readable display string helper: [Track] Title (Date).

        Hides internal UUIDs from operator UI selectors and badges.
        """
        date_str = (
            self.created_at.strftime("%Y-%m-%d") if self.created_at else "Unknown Date"
        )
        track_name = self.track_id.capitalize()
        return f"[{track_name}] {self.title} ({date_str})"

    @property
    def is_pinned(self) -> bool:
        """Returns True if the topic is pinned and eligible for generation."""
        return self.status == "pinned"

    def pin(self) -> None:
        """Explicitly transitions the topic to PINNED status."""
        self.status = "pinned"
        self.pinned_at = datetime.now(timezone.utc)

    def unpin(self) -> None:
        """Unpins the topic, moving it back to DRAFT status."""
        self.status = "draft"
        self.pinned_at = None


class TrackPlugin(ABC):
    """Abstract base class for all track plugins."""

    @property
    @abstractmethod
    def metadata(self) -> TrackMetadata:
        """Returns metadata describing this track."""
        ...

    @property
    @abstractmethod
    def config(self) -> dict[str, Any]:
        """Returns configuration dictionary for this track."""
        ...

    @abstractmethod
    def get_prompt(self, role_name: str) -> str:
        """Loads and returns the prompt template for a specific role with UTF-8 encoding."""
        ...

    @abstractmethod
    def execute_chain(self, topic: ProductionTopic, **kwargs: Any) -> Any:
        """Executes the creative chain for this track.

        Must enforce that topic.is_pinned is True before proceeding.
        """
        ...
