"""Tests for Stage 1.5 Research & Query Expansion (ArticleExtractor, ArXivClient, QueryExpander, EvidenceBundle)."""

import pytest

from content_creation.contracts.evidence import (
    EvidenceBundleContract,
    EvidenceItemContract,
)
from content_creation.contracts.topic import TopicItemContract
from content_creation.research.arxiv_client import ArXivClient, ArXivMetadata
from content_creation.research.extractor import ArticleExtractor, ExtractedArticle
from content_creation.research.query_expansion import QueryExpander
from content_creation.research.research_engine import ResearchEngine
from content_creation.research.search_adapter import (
    DuckDuckGoSearchAdapter,
    MockSearchAdapter,
    OfflineSearchAdapter,
    SearchResult,
)
from content_creation.shared.enums import TopicCategory


def test_article_extractor_html_fallback():
    """Verify ArticleExtractor parses HTML body text and strips unwanted script/style elements."""
    html_content = """
    <!DOCTYPE html>
    <html>
    <head><title>Test Article Title</title></head>
    <body>
        <nav><a href="/home">Home</a></nav>
        <script>console.log("ignore me");</script>
        <style>body { color: red; }</style>
        <article>
            <h1>Understanding Transformer Attention</h1>
            <p>The Transformer model relies entirely on self-attention mechanisms to compute representations.</p>
            <p>This allows for significantly more parallelization compared to recurrent models like LSTMs.</p>
        </article>
        <footer>Copyright 2026</footer>
    </body>
    </html>
    """
    extractor = ArticleExtractor()
    extracted = extractor.extract_from_html(
        html_content, url="https://example.com/transformer"
    )

    assert extracted is not None
    assert extracted.title == "Test Article Title"
    assert "Understanding Transformer Attention" in extracted.text
    assert "parallelization compared to recurrent models" in extracted.text
    assert "console.log" not in extracted.text
    assert "Copyright" not in extracted.text


def test_article_extractor_graceful_network_failure(monkeypatch):
    """Verify ArticleExtractor handles network timeouts or connection errors without crashing."""
    extractor = ArticleExtractor(timeout=1.0)
    # Attempting to fetch an unreachable/invalid address returns None instead of raising unhandled exception
    res = extractor.extract_from_url("http://127.0.0.1:99999/invalid")
    assert res is None


def test_arxiv_client_id_extraction_and_atom_xml_parsing():
    """Verify ArXivClient extracts arXiv IDs and parses Atom XML payloads correctly."""
    client = ArXivClient()

    # ID extraction
    assert client.extract_arxiv_id("https://arxiv.org/abs/2405.12345") == "2405.12345"
    assert (
        client.extract_arxiv_id("https://arxiv.org/pdf/2405.12345.pdf") == "2405.12345"
    )
    assert client.extract_arxiv_id("arXiv:2405.12345v2") == "2405.12345v2"
    assert client.extract_arxiv_id("Unrelated string without id") is None

    # Atom XML Parsing
    sample_atom_xml = """<?xml version="1.0" encoding="utf-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>http://arxiv.org/abs/2405.12345v1</id>
        <title>DeepSeek-V3: Multi-Head Latent Attention and DeepSeekMoE</title>
        <summary>We present DeepSeek-V3, a strong Mixture-of-Experts language model with 671B total parameters.</summary>
        <author><name>DeepSeek AI Team</name></author>
        <published>2024-12-27T00:00:00Z</published>
        <link title="pdf" href="http://arxiv.org/pdf/2405.12345v1" type="application/pdf"/>
      </entry>
    </feed>
    """
    parsed = client._parse_atom_xml(sample_atom_xml, "2405.12345")
    assert parsed is not None
    assert parsed.arxiv_id == "2405.12345"
    assert "DeepSeek-V3" in parsed.title
    assert "671B total parameters" in parsed.abstract
    assert "DeepSeek AI Team" in parsed.authors
    assert parsed.pdf_url == "http://arxiv.org/pdf/2405.12345v1"


def test_arxiv_client_graceful_network_failure(monkeypatch):
    """Verify ArXivClient handles offline or invalid requests gracefully without crashing."""
    client = ArXivClient(timeout=1.0)
    # Looking up non-existent target or offline network returns None
    result = client.lookup("0000.00000")
    assert result is None


def test_query_expander_generates_four_educational_angles():
    """Verify QueryExpander produces targeted queries across 4 required angles."""
    expander = QueryExpander()
    queries = expander.expand_queries(
        topic_title="Diffusion Models for Speech Synthesis",
        topic_tags=["audio", "diffusion"],
    )

    assert len(queries) == 4
    assert "primary_source" in queries
    assert "code_implementation" in queries
    assert "limitations_counterarguments" in queries
    assert "practical_educational" in queries

    # Verify query semantics
    assert "original paper" in queries["primary_source"]
    assert "github" in queries["code_implementation"]
    assert "limitations" in queries["limitations_counterarguments"]
    assert (
        "tutorial" in queries["practical_educational"]
        or "architecture" in queries["practical_educational"]
    )


def test_search_adapters_offline_and_mock():
    """Verify search adapters handle offline modes and provide deterministic mocks."""
    offline_adapter = OfflineSearchAdapter()
    assert offline_adapter.search("test query") == []

    mock_adapter = MockSearchAdapter(
        mock_results={
            "github": [
                SearchResult(
                    title="Official Repository",
                    url="https://github.com/org/repo",
                    snippet="Official implementation with PyTorch.",
                )
            ]
        }
    )
    hits = mock_adapter.search('"Test Model" github implementation')
    assert len(hits) == 1
    assert hits[0].url == "https://github.com/org/repo"
    assert "Official implementation" in hits[0].snippet


def test_research_engine_assembles_evidence_bundle_from_teaser():
    """Verify ResearchEngine enriches short teaser topics and creates an EvidenceBundle without crashing."""
    # Short teaser input (< 100 characters)
    short_teaser_topic = TopicItemContract(
        id="id_teaser_test",
        title="DeepSeek V3 Released",
        url="https://arxiv.org/abs/2405.12345",
        source="arxiv",
        published_at="2026-11-20T00:00:00Z",
        author="unknown",
        raw_text="Short teaser text.",  # Only 18 characters!
        excerpt="Teaser",
        category=TopicCategory.PAPER,
        topic_tags=["ml"],
        source_type="rss",
    )

    # Mock arXiv client that returns rich abstract
    class MockArXivClient(ArXivClient):
        def lookup(self, arxiv_id_or_url: str):
            return ArXivMetadata(
                arxiv_id="2405.12345",
                title="DeepSeek-V3 Technical Report: Architecture and Training",
                abstract="We present DeepSeek-V3, a strong 671B Mixture-of-Experts language model with Multi-Head Latent Attention architecture for highly efficient training and inference.",
                authors=["DeepSeek Team"],
                entry_url="https://arxiv.org/abs/2405.12345",
            )

    # Mock search adapter returning educational evidence
    mock_search = MockSearchAdapter(
        default_factory=lambda q, n: [
            SearchResult(
                title=f"Result for {q[:20]}",
                url="https://example.com/res",
                snippet="Detailed explanation of the MoE routing mechanism and benchmark performance.",
            )
        ]
    )

    engine = ResearchEngine(
        arxiv_client=MockArXivClient(),
        search_adapter=mock_search,
    )

    bundle = engine.assemble_evidence_bundle(short_teaser_topic)

    assert bundle.topic_id == "id_teaser_test"
    assert bundle.is_enriched is True
    assert len(bundle.items) >= 2  # Base + arXiv + search items

    # Verify primary source evidence item
    primary_items = bundle.by_angle("primary_source")
    assert len(primary_items) >= 1
    assert "671B Mixture-of-Experts" in primary_items[0].snippet

    # Enrich thin topic: should produce a new TopicItemContract with rich text
    enriched_topic = engine.enrich_thin_topic(short_teaser_topic, bundle)
    assert len(enriched_topic.raw_text) >= 100
    assert "671B Mixture-of-Experts" in enriched_topic.raw_text
    # Original topic remains unchanged
    assert len(short_teaser_topic.raw_text) == 18


def test_research_engine_gracefully_handles_offline_failures():
    """Verify ResearchEngine succeeds and creates a valid EvidenceBundle even when all network calls fail."""
    topic = TopicItemContract(
        id="id_offline_test",
        title="Test Offline Article",
        url="http://unreachable-host.local/article",
        source="rss",
        published_at="2026-11-20T00:00:00Z",
        author="Author",
        raw_text="This is existing base raw text for the topic.",
        excerpt="Existing excerpt.",
        category=TopicCategory.TOOL,
        topic_tags=["python"],
        source_type="rss",
    )

    # Use offline search adapter and non-functional extractor/arxiv
    engine = ResearchEngine(
        search_adapter=OfflineSearchAdapter(),
    )

    # Assemble bundle: MUST NOT raise any exceptions!
    bundle = engine.assemble_evidence_bundle(topic)

    assert bundle.topic_id == "id_offline_test"
    assert len(bundle.items) >= 1
    assert bundle.items[0].angle_tag == "background"
    assert bundle.items[0].snippet == "This is existing base raw text for the topic."
