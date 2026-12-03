"""Query expansion for Stage 1.5 research across 4 educational angles."""

import logging
import re
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class QueryExpander:
    """Generates focused search queries across the 4 core educational angles."""

    ANGLES = (
        "primary_source",
        "code_implementation",
        "limitations_counterarguments",
        "practical_educational",
    )

    def _sanitize_title(self, title: str) -> str:
        """Strip punctuation, excessive whitespace, and common arXiv/RSS prefix tags."""
        cleaned = re.sub(
            r"\[.*?\]", "", title
        )  # Remove bracketed tags like [2405.12345]
        cleaned = re.sub(r"\(.*?\)", "", cleaned)
        cleaned = re.sub(r"[:\-\|\/]+", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        # Keep title within reasonable search length
        words = cleaned.split()
        if len(words) > 10:
            cleaned = " ".join(words[:10])
        return cleaned

    def expand_queries(
        self,
        topic_title: str,
        topic_tags: Optional[List[str]] = None,
        topic_category: Optional[str] = None,
    ) -> Dict[str, str]:
        """Expand a topic into 4 targeted queries covering all essential angles.

        Returns:
            Dict mapping angle_tag -> search query string
        """
        clean_title = self._sanitize_title(topic_title)
        tags_suffix = ""
        if topic_tags:
            first_few = [
                t for t in topic_tags[:2] if t.lower() not in clean_title.lower()
            ]
            if first_few:
                tags_suffix = " " + " ".join(first_few)

        queries: Dict[str, str] = {
            "primary_source": f'"{clean_title}" original paper announcement release official',
            "code_implementation": f'"{clean_title}" github implementation code benchmark open source',
            "limitations_counterarguments": f'"{clean_title}" limitations failure modes compute cost critique',
            "practical_educational": f'"{clean_title}" intuitive architecture tutorial student guide explained{tags_suffix}',
        }

        return queries
