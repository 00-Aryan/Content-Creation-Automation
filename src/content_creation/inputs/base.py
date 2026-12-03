"""Base abstractions and contracts for input adapters."""

from abc import ABC, abstractmethod
from typing import Any, List, Literal, Optional

from pydantic import BaseModel, Field

from content_creation.tracks.base import ProductionTopic

InputStatus = Literal["active", "deferred", "coming_soon"]


class InputMetadata(BaseModel):
    """Metadata describing an input adapter."""

    id: str = Field(description="Unique adapter identifier e.g. 'manual', 'rss'")
    name: str = Field(description="Human-readable adapter name")
    description: str = Field(description="Summary of the adapter source mechanism")
    status: InputStatus = Field(
        default="active", description="Adapter operational status"
    )
    version: str = Field(default="1.0.0", description="Adapter semantic version")


class InputAdapter(ABC):
    """Abstract base class for all input adapters."""

    @property
    @abstractmethod
    def metadata(self) -> InputMetadata:
        """Returns metadata describing this input adapter."""
        ...

    @abstractmethod
    def normalize_to_topic(
        self,
        title: str,
        raw_context: str,
        track_id: str = "education",
        tags: Optional[List[str]] = None,
        **kwargs: Any,
    ) -> ProductionTopic:
        """Normalizes raw input source material into a standardized ProductionTopic."""
        ...
