"""Evidence contracts representing extracted and retrieved research context."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import Field

from content_creation.contracts.base import BaseContract


class EvidenceItemContract(BaseContract):
    """Structured evidence item extracted or gathered during research/query expansion.
    
    Can be cited by downstream synthesis using evidence_id.
    """

    schema_id: str = "contract:evidence_item"
    evidence_id: str = Field(
        ...,
        description="Unique deterministic identifier (e.g. 'ev_art_1', 'ev_arxiv_2405_12345')",
    )
    source_type: str = Field(
        ...,
        description="Source origin type: 'primary_article', 'arxiv_abstract', 'web_search', 'raw_input'",
    )
    url: Optional[str] = Field(
        default=None,
        description="Source URL or canonical identifier",
    )
    title: Optional[str] = Field(
        default=None,
        description="Source or document title",
    )
    snippet: str = Field(
        ...,
        min_length=1,
        description="Clean snippet, excerpt, or extracted text",
    )
    angle_tag: str = Field(
        ...,
        description="Query/angle tag: 'primary_source', 'code_implementation', 'limitations_counterarguments', 'practical_educational', 'background'",
    )
    confidence_score: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Reliability / relevance confidence score (0.0 to 1.0)",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional provenance metadata",
    )


class EvidenceBundleContract(BaseContract):
    """Enriched research context bundle (Stage 1.5 Research & Query Expansion -> Stage 3 Synthesis).
    
    Contains structured evidence items ready for downstream citation.
    """

    schema_id: str = "contract:evidence_bundle"
    topic_id: str = Field(
        ...,
        description="Topic identifier matching TopicItemContract.id",
    )
    canonical_url: str = Field(
        ...,
        description="Canonical source URL of topic",
    )
    items: List[EvidenceItemContract] = Field(
        default_factory=list,
        description="Structured evidence items",
    )
    queries_used: List[str] = Field(
        default_factory=list,
        description="Search queries executed for expansion",
    )
    is_enriched: bool = Field(
        default=False,
        description="Whether full article text or search was successfully added",
    )
    enrichment_notes: Optional[str] = Field(
        default=None,
        description="Diagnostic notes or fallbacks applied",
    )

    def get_evidence(self, evidence_id: str) -> Optional[EvidenceItemContract]:
        """Find an evidence item by evidence_id."""
        for item in self.items:
            if item.evidence_id == evidence_id:
                return item
        return None

    def by_angle(self, angle_tag: str) -> List[EvidenceItemContract]:
        """Filter evidence items by query/angle tag."""
        return [item for item in self.items if item.angle_tag == angle_tag]

    def to_citation_context(self, max_length: int = 12000) -> str:
        """Format evidence items into a citation-ready context block for LLM synthesis."""
        if not self.items:
            return ""
        lines = ["--- EVIDENCE BUNDLE (Cite using [evidence_id]) ---"]
        current_len = sum(len(line) for line in lines)
        for item in self.items:
            title_part = f" {item.title}" if item.title else ""
            url_part = f" <{item.url}>" if item.url else ""
            header = f"[{item.evidence_id}] ({item.source_type} | {item.angle_tag}){title_part}{url_part}"
            body = item.snippet.strip()
            block = f"{header}\n{body}\n"
            if current_len + len(block) > max_length:
                budget = max(100, max_length - current_len - len(header) - 20)
                truncated_body = body[:budget] + "..."
                lines.append(f"{header}\n{truncated_body}\n")
                break
            lines.append(block)
            current_len += len(block)
        return "\n".join(lines)


# Type alias for convenience
EvidenceBundle = EvidenceBundleContract
