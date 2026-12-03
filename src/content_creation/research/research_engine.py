"""Research engine orchestrating article extraction, arXiv lookup, query expansion, and EvidenceBundle assembly."""

import hashlib
import logging
from typing import List, Optional

from content_creation.contracts.evidence import (
    EvidenceBundleContract,
    EvidenceItemContract,
)
from content_creation.contracts.topic import TopicItemContract
from content_creation.research.arxiv_client import ArXivClient
from content_creation.research.extractor import ArticleExtractor
from content_creation.research.query_expansion import QueryExpander
from content_creation.research.search_adapter import (
    DuckDuckGoSearchAdapter,
    SearchAdapterPort,
)

logger = logging.getLogger(__name__)


def _make_evidence_id(prefix: str, content: str) -> str:
    """Generate deterministic short evidence ID."""
    h = hashlib.sha256(content.encode("utf-8", errors="ignore")).hexdigest()[:8]
    return f"ev_{prefix}_{h}"


class ResearchEngine:
    """Stage 1.5 Research & Query Expansion engine.

    Enriches candidate topics and short teaser items by gathering primary source text,
    arXiv metadata, and multi-angle search evidence into an EvidenceBundle.
    """

    def __init__(
        self,
        extractor: Optional[ArticleExtractor] = None,
        arxiv_client: Optional[ArXivClient] = None,
        query_expander: Optional[QueryExpander] = None,
        search_adapter: Optional[SearchAdapterPort] = None,
    ) -> None:
        self.extractor = extractor or ArticleExtractor()
        self.arxiv_client = arxiv_client or ArXivClient()
        self.query_expander = query_expander or QueryExpander()
        self.search_adapter = search_adapter or DuckDuckGoSearchAdapter()

    def assemble_evidence_bundle(
        self,
        topic: TopicItemContract,
        max_search_results_per_angle: int = 2,
    ) -> EvidenceBundleContract:
        """Enrich candidate topic into an EvidenceBundle.

        Handles network and offline failures gracefully without raising exceptions.
        """
        evidence_items: List[EvidenceItemContract] = []
        queries_used: List[str] = []
        enrichment_notes_parts: List[str] = []
        is_enriched = False

        # 1. Base Evidence: Seed with topic's original raw text / excerpt
        base_text = (topic.raw_text or "").strip()
        if not base_text and topic.excerpt and topic.excerpt != "unknown":
            base_text = topic.excerpt

        if base_text:
            evidence_items.append(
                EvidenceItemContract(
                    evidence_id=_make_evidence_id("base", base_text),
                    source_type="raw_input",
                    url=topic.url,
                    title=topic.title,
                    snippet=base_text,
                    angle_tag="background",
                    confidence_score=1.0,
                    metadata={
                        "source": topic.source,
                        "category": getattr(
                            topic.category, "value", str(topic.category)
                        ),
                    },
                )
            )

        # 2. arXiv abstract / metadata lookup if applicable
        is_arxiv = (
            topic.source == "arxiv"
            or "arxiv.org" in (topic.url or "").lower()
            or bool(self.arxiv_client.extract_arxiv_id(topic.url or ""))
            or bool(self.arxiv_client.extract_arxiv_id(topic.title))
        )

        arxiv_meta = None
        if is_arxiv:
            lookup_target = topic.url or topic.title
            try:
                arxiv_meta = self.arxiv_client.lookup(lookup_target)
                if arxiv_meta:
                    evidence_items.append(
                        EvidenceItemContract(
                            evidence_id=f"ev_arxiv_{arxiv_meta.arxiv_id}",
                            source_type="arxiv_abstract",
                            url=arxiv_meta.entry_url,
                            title=arxiv_meta.title,
                            snippet=arxiv_meta.abstract,
                            angle_tag="primary_source",
                            confidence_score=1.0,
                            metadata={
                                "authors": arxiv_meta.authors,
                                "published": arxiv_meta.published,
                                "pdf_url": arxiv_meta.pdf_url,
                            },
                        )
                    )
                    is_enriched = True
                    enrichment_notes_parts.append(
                        f"arXiv metadata enriched ({arxiv_meta.arxiv_id})"
                    )
            except Exception as e:
                logger.debug("arXiv lookup exception for %s: %s", topic.id, e)

        # 3. Full article text extraction (for non-arXiv or when arXiv returned nothing)
        if (
            not arxiv_meta
            and topic.url
            and (topic.url.startswith("http://") or topic.url.startswith("https://"))
        ):
            try:
                extracted = self.extractor.extract_from_url(topic.url)
                if extracted and len(extracted.text) > len(base_text):
                    evidence_items.append(
                        EvidenceItemContract(
                            evidence_id=_make_evidence_id("art", extracted.text[:200]),
                            source_type="primary_article",
                            url=extracted.url,
                            title=extracted.title or topic.title,
                            snippet=extracted.text[
                                :8000
                            ],  # Keep reasonable snippet bound
                            angle_tag="primary_source",
                            confidence_score=0.95,
                        )
                    )
                    is_enriched = True
                    enrichment_notes_parts.append("Full article text extracted")
            except Exception as e:
                logger.debug("Article extraction exception for %s: %s", topic.id, e)

        # 4. Query expansion and search for multi-angle evidence
        try:
            expanded_queries = self.query_expander.expand_queries(
                topic_title=topic.title,
                topic_tags=topic.topic_tags,
                topic_category=getattr(topic.category, "value", str(topic.category)),
            )

            for angle_tag, query_str in expanded_queries.items():
                queries_used.append(query_str)
                hits = self.search_adapter.search(
                    query_str, max_results=max_search_results_per_angle
                )
                for hit in hits:
                    if hit.snippet and hit.snippet.strip():
                        evidence_items.append(
                            EvidenceItemContract(
                                evidence_id=_make_evidence_id(
                                    "search", hit.url or hit.snippet
                                ),
                                source_type="web_search",
                                url=hit.url,
                                title=hit.title,
                                snippet=hit.snippet.strip(),
                                angle_tag=angle_tag,
                                confidence_score=0.85,
                            )
                        )
                        is_enriched = True
            if queries_used:
                enrichment_notes_parts.append(
                    f"Expanded {len(queries_used)} research queries"
                )
        except Exception as e:
            logger.debug("Search query expansion exception for %s: %s", topic.id, e)

        notes = (
            "; ".join(enrichment_notes_parts)
            if enrichment_notes_parts
            else "Default fallback context preserved"
        )

        return EvidenceBundleContract(
            topic_id=topic.id,
            canonical_url=topic.url,
            items=evidence_items,
            queries_used=queries_used,
            is_enriched=is_enriched,
            enrichment_notes=notes,
        )

    def enrich_thin_topic(
        self,
        topic: TopicItemContract,
        bundle: EvidenceBundleContract,
    ) -> TopicItemContract:
        """Enrich a thin RSS/teaser topic (< 100 characters) using gathered EvidenceBundle items.

        Preserves immutability of the original topic by emitting a new TopicItemContract instance.
        """
        # If topic already has sufficient text (>= 150 chars), return as is
        if len(topic.raw_text or "") >= 150:
            return topic

        # Find best rich text from EvidenceBundle: primary_article or arxiv_abstract
        primary_items = bundle.by_angle("primary_source")
        best_snippet = ""
        for item in primary_items:
            if len(item.snippet) > len(best_snippet):
                best_snippet = item.snippet

        # If primary source snippet found and richer than current raw_text, enrich
        if len(best_snippet) > len(topic.raw_text or "") and len(best_snippet) >= 50:
            new_excerpt = (
                topic.excerpt
                if (topic.excerpt and topic.excerpt != "unknown")
                else best_snippet[:200]
            )
            return TopicItemContract(
                contract_version=topic.contract_version,
                created_at=topic.created_at,
                id=topic.id,
                title=topic.title,
                url=topic.url,
                source=topic.source,
                published_at=topic.published_at,
                author=topic.author,
                raw_text=best_snippet,
                excerpt=new_excerpt,
                category=topic.category,
                topic_tags=topic.topic_tags,
                source_type=topic.source_type,
            )

        return topic
