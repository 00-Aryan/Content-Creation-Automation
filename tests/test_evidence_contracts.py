"""Tests for EvidenceItemContract and EvidenceBundleContract."""

import pytest
from pydantic import ValidationError

from content_creation.contracts.base import BaseContract
from content_creation.contracts.evidence import (
    EvidenceBundle,
    EvidenceBundleContract,
    EvidenceItemContract,
)


def test_evidence_item_contract_immutability_and_validation():
    """Verify EvidenceItemContract is frozen and strictly validates attributes."""
    item = EvidenceItemContract(
        evidence_id="ev_test_1",
        source_type="primary_article",
        url="https://example.com/paper",
        title="Attention Is All You Need",
        snippet="The dominant sequence transduction models are based on complex recurrent or convolutional networks.",
        angle_tag="primary_source",
        confidence_score=0.95,
        metadata={"year": 2017},
    )

    assert item.evidence_id == "ev_test_1"
    assert item.angle_tag == "primary_source"
    assert item.schema_id == "contract:evidence_item"

    # Frozen immutability check
    with pytest.raises(ValidationError):
        item.evidence_id = "ev_mutated"

    # Extra fields forbidden check
    with pytest.raises(ValidationError):
        EvidenceItemContract(
            evidence_id="ev_extra",
            source_type="test",
            snippet="sample",
            angle_tag="primary_source",
            forbidden_extra="value",
        )


def test_evidence_bundle_contract_helpers():
    """Verify EvidenceBundleContract filtering, lookup, and citation context formatting."""
    item_1 = EvidenceItemContract(
        evidence_id="ev_primary_1",
        source_type="arxiv_abstract",
        url="https://arxiv.org/abs/2405.12345",
        title="DeepSeek-V3 Technical Report",
        snippet="We introduce DeepSeek-V3, a strong Mixture-of-Experts language model.",
        angle_tag="primary_source",
    )
    item_2 = EvidenceItemContract(
        evidence_id="ev_code_1",
        source_type="web_search",
        url="https://github.com/deepseek-ai/DeepSeek-V3",
        title="DeepSeek-V3 Official Repository",
        snippet="Code and weights for DeepSeek-V3 671B parameter model.",
        angle_tag="code_implementation",
    )

    bundle = EvidenceBundle(
        topic_id="topic_deepseek_123",
        canonical_url="https://arxiv.org/abs/2405.12345",
        items=[item_1, item_2],
        queries_used=['"DeepSeek-V3" github implementation'],
        is_enriched=True,
    )

    assert bundle.topic_id == "topic_deepseek_123"
    assert bundle.is_enriched is True

    # Lookup by evidence_id
    found = bundle.get_evidence("ev_code_1")
    assert found is not None
    assert found.title == "DeepSeek-V3 Official Repository"
    assert bundle.get_evidence("ev_nonexistent") is None

    # Filter by angle
    code_items = bundle.by_angle("code_implementation")
    assert len(code_items) == 1
    assert code_items[0].evidence_id == "ev_code_1"

    primary_items = bundle.by_angle("primary_source")
    assert len(primary_items) == 1
    assert primary_items[0].evidence_id == "ev_primary_1"

    # Citation context formatting
    citation_text = bundle.to_citation_context()
    assert "[ev_primary_1]" in citation_text
    assert "[ev_code_1]" in citation_text
    assert "Cite using [evidence_id]" in citation_text
    assert "DeepSeek-V3 Technical Report" in citation_text
