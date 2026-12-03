"""Clean arXiv abstract and metadata lookup using arxiv library with Atom XML API fallback."""

import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import List, Optional

logger = logging.getLogger(__name__)

ARXIV_REGEX = re.compile(
    r"(?:arxiv\.org/(?:abs|pdf)/|arxiv:\s*)?([0-9]{4}\.[0-9]{4,5}(?:v[0-9]+)?)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ArXivMetadata:
    """Normalized metadata for an arXiv paper."""

    arxiv_id: str
    title: str
    abstract: str
    authors: List[str] = field(default_factory=list)
    published: Optional[str] = None
    primary_category: Optional[str] = None
    pdf_url: Optional[str] = None
    entry_url: str = ""


class ArXivClient:
    """Client for querying paper abstracts and metadata from arXiv with clean fallback."""

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    def extract_arxiv_id(self, text_or_url: Optional[str]) -> Optional[str]:
        """Extract a canonical arXiv ID (e.g. '2405.12345') from URL or text."""
        if not text_or_url:
            return None
        match = ARXIV_REGEX.search(text_or_url)
        if match:
            # Strip trailing .pdf or version numbers if needed
            raw_id = match.group(1)
            raw_id = re.sub(r"\.pdf$", "", raw_id, flags=re.IGNORECASE)
            return raw_id
        return None

    def lookup(self, arxiv_id_or_url: str) -> Optional[ArXivMetadata]:
        """Fetch metadata for an arXiv paper. Handles offline and network failures gracefully."""
        arxiv_id = self.extract_arxiv_id(arxiv_id_or_url)
        if not arxiv_id:
            return None

        # 1. Attempt using official `arxiv` python library if available
        try:
            import arxiv  # type: ignore

            client = arxiv.Client()
            search = arxiv.Search(id_list=[arxiv_id])
            for result in client.results(search):
                clean_title = re.sub(r"\s+", " ", result.title).strip()
                clean_summary = re.sub(r"\s+", " ", result.summary).strip()
                author_names = (
                    [a.name for a in result.authors] if result.authors else []
                )
                return ArXivMetadata(
                    arxiv_id=arxiv_id,
                    title=clean_title,
                    abstract=clean_summary,
                    authors=author_names,
                    published=(
                        result.published.isoformat() if result.published else None
                    ),
                    primary_category=result.primary_category,
                    pdf_url=result.pdf_url,
                    entry_url=result.entry_id or f"https://arxiv.org/abs/{arxiv_id}",
                )
        except Exception as e:
            logger.debug(
                "arxiv library lookup skipped or failed (%s); trying Atom API fallback.",
                e,
            )

        # 2. Fallback to arXiv Export API (Atom XML over HTTP)
        try:
            import httpx

            api_url = (
                f"https://export.arxiv.org/api/query?id_list={arxiv_id}&max_results=1"
            )
            headers = {"User-Agent": "ContentCreationBot/1.0 (+educational pipeline)"}

            with httpx.Client(
                timeout=self.timeout, follow_redirects=True, headers=headers
            ) as client:
                resp = client.get(api_url)
                if resp.status_code == 200:
                    return self._parse_atom_xml(resp.text, arxiv_id)
        except Exception as e:
            logger.debug("arXiv Atom API request failed for %s (%s).", arxiv_id, e)

        return None

    def _parse_atom_xml(self, xml_text: str, arxiv_id: str) -> Optional[ArXivMetadata]:
        """Parse arXiv Atom XML response using standard library ElementTree."""
        try:
            root = ET.fromstring(xml_text)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            entry = root.find("atom:entry", ns)
            if entry is None:
                return None

            title_elem = entry.find("atom:title", ns)
            summary_elem = entry.find("atom:summary", ns)
            published_elem = entry.find("atom:published", ns)

            raw_title = (
                title_elem.text if title_elem is not None and title_elem.text else ""
            )
            raw_summary = (
                summary_elem.text
                if summary_elem is not None and summary_elem.text
                else ""
            )

            clean_title = re.sub(r"\s+", " ", raw_title).strip()
            clean_summary = re.sub(r"\s+", " ", raw_summary).strip()

            if not clean_title and not clean_summary:
                return None

            authors: List[str] = []
            for author_node in entry.findall("atom:author", ns):
                name_node = author_node.find("atom:name", ns)
                if name_node is not None and name_node.text:
                    authors.append(name_node.text.strip())

            pdf_url = None
            for link in entry.findall("atom:link", ns):
                if link.attrib.get("title") == "pdf":
                    pdf_url = link.attrib.get("href")

            return ArXivMetadata(
                arxiv_id=arxiv_id,
                title=clean_title,
                abstract=clean_summary,
                authors=authors,
                published=(
                    published_elem.text.strip()
                    if published_elem is not None and published_elem.text
                    else None
                ),
                primary_category=None,
                pdf_url=pdf_url,
                entry_url=f"https://arxiv.org/abs/{arxiv_id}",
            )
        except Exception as e:
            logger.debug("Failed to parse arXiv Atom XML for %s: %s", arxiv_id, e)
            return None
