"""Research and query expansion subsystem (Stage 1.5)."""

from content_creation.research.arxiv_client import ArXivClient, ArXivMetadata
from content_creation.research.extractor import ArticleExtractor, ExtractedArticle
from content_creation.research.query_expansion import QueryExpander
from content_creation.research.research_engine import ResearchEngine
from content_creation.research.search_adapter import (
    DuckDuckGoSearchAdapter,
    MockSearchAdapter,
    OfflineSearchAdapter,
    SearchAdapterPort,
    SearchResult,
)

__all__ = [
    "ArticleExtractor",
    "ExtractedArticle",
    "ArXivClient",
    "ArXivMetadata",
    "QueryExpander",
    "SearchAdapterPort",
    "SearchResult",
    "DuckDuckGoSearchAdapter",
    "OfflineSearchAdapter",
    "MockSearchAdapter",
    "ResearchEngine",
]
