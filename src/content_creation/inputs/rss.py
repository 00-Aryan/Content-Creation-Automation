"""Deferred RSS input adapter stub for Stage 3B."""

from typing import Any, List, Optional

from content_creation.inputs.base import InputAdapter, InputMetadata
from content_creation.tracks.base import ProductionTopic


class RssInputAdapter(InputAdapter):
    """Stubbed RSS feed adapter deferred to Stage 3B."""

    @property
    def metadata(self) -> InputMetadata:
        return InputMetadata(
            id="rss",
            name="Auto RSS Ingestion [Stage 3B]",
            description="Automated feed collector for arXiv, Hugging Face, and blogs (Deferred to Stage 3B)",
            status="deferred",
            version="0.1.0",
        )

    def normalize_to_topic(
        self,
        title: str,
        raw_context: str,
        track_id: str = "education",
        tags: Optional[List[str]] = None,
        **kwargs: Any,
    ) -> ProductionTopic:
        raise NotImplementedError(
            "RSS input adapter is deferred to Stage 3B. Use 'manual' input adapter for Stage 3A."
        )
