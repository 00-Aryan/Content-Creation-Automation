"""Application service for Stage 1.5 Research & Query Expansion."""

import logging
from typing import Dict, List, Optional

from content_creation.application.context import ApplicationContext
from content_creation.contracts.evidence import EvidenceBundleContract
from content_creation.contracts.topic import TopicItemContract
from content_creation.research.research_engine import ResearchEngine

logger = logging.getLogger(__name__)


class ResearchService:
    """Service to orchestrate research extraction, query expansion, and EvidenceBundle assembly."""

    def __init__(self, research_engine: Optional[ResearchEngine] = None) -> None:
        self.research_engine = research_engine or ResearchEngine()

    def enrich_topic(
        self,
        topic: TopicItemContract,
        ctx: Optional[ApplicationContext] = None,
    ) -> EvidenceBundleContract:
        """Enrich a candidate topic into an EvidenceBundle and persist it if context is provided."""
        bundle = self.research_engine.assemble_evidence_bundle(topic)
        if ctx is not None:
            try:
                if hasattr(ctx.storage, "save_evidence_bundle"):
                    ctx.storage.save_evidence_bundle(bundle)
            except Exception as e:
                logger.warning("Failed to persist EvidenceBundle for %s: %s", topic.id, e)
        return bundle

    def enrich_thin_topic(
        self,
        topic: TopicItemContract,
        bundle: EvidenceBundleContract,
    ) -> TopicItemContract:
        """Enrich thin RSS teaser topics (< 100 chars) using gathered EvidenceBundle items."""
        return self.research_engine.enrich_thin_topic(topic, bundle)

    def enrich_candidate_topics(
        self,
        topics: List[TopicItemContract],
        ctx: Optional[ApplicationContext] = None,
    ) -> Dict[str, EvidenceBundleContract]:
        """Batch-enrich multiple candidate topics."""
        bundles: Dict[str, EvidenceBundleContract] = {}
        for topic in topics:
            bundles[topic.id] = self.enrich_topic(topic, ctx=ctx)
        return bundles
