"""Application service for Stage 1.5 Research & Query Expansion."""

import logging
from typing import Any, Dict, List, Optional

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
        max_sources: int = 3,
        domain_plugin: Optional[Any] = None,
    ) -> EvidenceBundleContract:
        """Enrich a candidate topic into an EvidenceBundle and persist it if context is provided.

        Args:
            topic: Canonical topic item contract.
            ctx: Optional ApplicationContext for storage persistence.
            max_sources: Maximum number of high-signal evidence items to retain (capped at 2-3).
            domain_plugin: Optional domain plugin contract for query expansion scoping.

        Returns:
            EvidenceBundleContract with attached items.
        """
        # Inject domain plugin context into topic tags for domain-scoped query expansion
        topic_to_enrich = topic
        if domain_plugin:
            tags = list(topic.topic_tags or [])
            domain_name = getattr(domain_plugin, "domain_name", None) or getattr(
                domain_plugin, "plugin_id", None
            )
            if domain_name and domain_name not in tags:
                tags.append(str(domain_name))
            topic_to_enrich = TopicItemContract(
                id=topic.id,
                title=topic.title,
                url=topic.url,
                source=topic.source,
                published_at=topic.published_at,
                author=topic.author,
                raw_text=topic.raw_text,
                excerpt=topic.excerpt,
                category=topic.category,
                topic_tags=tags,
                source_type=topic.source_type,
            )

        bundle = self.research_engine.assemble_evidence_bundle(
            topic_to_enrich, max_search_results_per_angle=1
        )

        # Cap external/total sources to max_sources (2-3 high-signal sources)
        if max_sources and len(bundle.items) > max_sources:
            bundle = EvidenceBundleContract(
                topic_id=bundle.topic_id,
                canonical_url=bundle.canonical_url,
                items=bundle.items[:max_sources],
                queries_used=bundle.queries_used,
                is_enriched=bundle.is_enriched,
                enrichment_notes=bundle.enrichment_notes,
            )

        # If not enriched (e.g. offline with zero search or extraction hits), degrade gracefully to empty bundle
        if not bundle.is_enriched:
            bundle = EvidenceBundleContract(
                topic_id=bundle.topic_id,
                canonical_url=bundle.canonical_url,
                items=[],
                queries_used=bundle.queries_used,
                is_enriched=False,
                enrichment_notes="offline_skipped",
            )

        if ctx is not None and bundle.is_enriched and bundle.items:
            try:
                if hasattr(ctx.storage, "save_evidence_bundle"):
                    ctx.storage.save_evidence_bundle(bundle)
            except Exception as e:
                logger.warning(
                    "Failed to persist EvidenceBundle for %s: %s", topic.id, e
                )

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
