"""Pluggable search adapters supporting ddgs (zero-key) with graceful offline fallback."""

import logging
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Protocol

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SearchResult:
    """Individual web search hit."""

    title: str
    url: str
    snippet: str


class SearchAdapterPort(Protocol):
    """Protocol for pluggable search adapters."""

    def search(self, query: str, max_results: int = 3) -> List[SearchResult]: ...


class OfflineSearchAdapter:
    """Fallback search adapter for offline or network-disabled test environments."""

    def search(self, query: str, max_results: int = 3) -> List[SearchResult]:
        logger.debug(
            "OfflineSearchAdapter invoked for query: %s (returning empty).", query
        )
        return []


class MockSearchAdapter:
    """Deterministic mock search adapter for unit and integration testing."""

    def __init__(
        self,
        mock_results: Optional[Dict[str, List[SearchResult]]] = None,
        default_factory: Optional[Callable[[str, int], List[SearchResult]]] = None,
    ) -> None:
        self.mock_results = mock_results or {}
        self.default_factory = default_factory
        self.queries_recorded: List[str] = []

    def search(self, query: str, max_results: int = 3) -> List[SearchResult]:
        self.queries_recorded.append(query)
        for key, results in self.mock_results.items():
            if key.lower() in query.lower():
                return results[:max_results]
        if self.default_factory:
            return self.default_factory(query, max_results)
        return []


class DuckDuckGoSearchAdapter:
    """Pluggable zero-key web search adapter using duckduckgo_search / ddgs with clean fallback."""

    def __init__(self, timeout: float = 8.0) -> None:
        self.timeout = timeout

    def search(self, query: str, max_results: int = 3) -> List[SearchResult]:
        """Execute web search via ddgs / duckduckgo_search. Gracefully falls back when offline."""
        try:
            # Try importing duckduckgo_search
            from duckduckgo_search import DDGS  # type: ignore

            with DDGS(timeout=self.timeout) as ddgs:
                raw_results = list(ddgs.text(query, max_results=max_results))
                hits: List[SearchResult] = []
                for r in raw_results:
                    title = r.get("title", "")
                    url = r.get("href") or r.get("link") or ""
                    snippet = r.get("body") or r.get("snippet") or ""
                    if title and snippet:
                        hits.append(SearchResult(title=title, url=url, snippet=snippet))
                return hits
        except Exception as e:
            logger.debug(
                "DuckDuckGo search failed or offline for query '%s' (%s). Returning empty.",
                query,
                e,
            )
            return []
