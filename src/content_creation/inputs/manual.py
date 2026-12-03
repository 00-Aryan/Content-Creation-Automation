"""Manual input adapter for user-entered titles, notes, and research excerpts."""

import logging
import urllib.parse
from typing import Any, List, Optional

from content_creation.inputs.base import InputAdapter, InputMetadata
from content_creation.tracks.base import ProductionTopic

logger = logging.getLogger(__name__)


class ManualInputAdapter(InputAdapter):
    """Adapter that accepts freeform human input and normalizes it into a ProductionTopic."""

    @property
    def metadata(self) -> InputMetadata:
        return InputMetadata(
            id="manual",
            name="Manual Input",
            description="Direct operator topic entry with title, notes, bullets, and reference links",
            status="active",
            version="1.0.0",
        )

    def normalize_to_topic(
        self,
        title: str,
        raw_context: str,
        track_id: str = "education",
        tags: Optional[List[str]] = None,
        **kwargs: Any,
    ) -> ProductionTopic:
        """Normalizes title and context into a clean ProductionTopic."""
        clean_title = (title or "").strip()
        if not clean_title:
            raise ValueError("Manual topic title cannot be empty.")

        clean_context = (raw_context or "").strip()
        if not clean_context:
            raise ValueError("Manual topic freeform context/notes cannot be empty.")

        # Detect any URL mentioned in context or kwargs
        extracted_tags: List[str] = list(tags) if tags else []
        url = kwargs.get("url", "")
        if url and isinstance(url, str) and url.strip():
            try:
                parsed = urllib.parse.urlparse(url.strip())
                if parsed.netloc:
                    domain_tag = parsed.netloc.replace("www.", "")
                    if domain_tag not in extracted_tags:
                        extracted_tags.append(domain_tag)
            except Exception:
                pass

        if "manual" not in extracted_tags:
            extracted_tags.append("manual")

        status = kwargs.get("status", "draft")
        pinned = kwargs.get("pinned", False)
        if pinned:
            status = "pinned"

        return ProductionTopic(
            title=clean_title,
            track_id=track_id.strip().lower(),
            source_type="manual",
            raw_context=clean_context,
            tags=extracted_tags,
            status=status,
        )
