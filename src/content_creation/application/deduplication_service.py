"""Application service for pre-Stage-3 semantic deduplication."""

import logging
from typing import Any, Dict, List, Optional

from content_creation.contracts.deduplication import DeduplicatedTopicContract
from content_creation.contracts.score import TopicScoreContract
from content_creation.contracts.topic import TopicItemContract
from content_creation.deduplication.deduplicator import SemanticDeduplicator

logger = logging.getLogger(__name__)


class DeduplicationService:
    """Service to orchestrate semantic deduplication of candidate topics before Stage 3."""

    def __init__(self, deduplicator: Optional[SemanticDeduplicator] = None) -> None:
        self.deduplicator = deduplicator or SemanticDeduplicator()

    def deduplicate_topics(
        self,
        topics: List[TopicItemContract],
        scores: Optional[Dict[str, TopicScoreContract]] = None,
        threshold: Optional[float] = None,
    ) -> List[DeduplicatedTopicContract]:
        """Cluster duplicate topics and return canonical representatives with merged source provenance.
        
        Guarantees upstream TopicItemContract instances are never mutated in place.
        """
        return self.deduplicator.deduplicate_topics(
            topics=topics,
            scores=scores,
            threshold=threshold,
        )

    def deduplicate_scored_items(
        self,
        items: List[Any],
        threshold: Optional[float] = None,
    ) -> List[Any]:
        """Deduplicate ScoredTopicItem models before Stage 3 brief generation."""
        return self.deduplicator.deduplicate_scored_items(
            items=items,
            threshold=threshold,
        )
