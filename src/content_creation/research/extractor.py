"""Full article text extraction using trafilatura with clean httpx fallback and HTML parser."""

import logging
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ExtractedArticle:
    """Clean extracted article payload."""

    title: Optional[str]
    text: str
    url: str
    source_type: str = "primary_article"


class _SimpleHTMLTextExtractor(HTMLParser):
    """Fallback text extractor stripping scripts, styles, and non-content tags."""

    def __init__(self) -> None:
        super().__init__()
        self.ignored_tags = {
            "script",
            "style",
            "noscript",
            "svg",
            "nav",
            "header",
            "footer",
        }
        self.current_tag = ""
        self.inside_ignored = False
        self.extracted_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        self.current_tag = tag.lower()
        if self.current_tag in self.ignored_tags:
            self.inside_ignored = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self.ignored_tags:
            self.inside_ignored = False
        if tag.lower() in {
            "p",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "li",
            "article",
            "div",
        }:
            self.extracted_chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.inside_ignored:
            cleaned = data.strip()
            if cleaned:
                self.extracted_chunks.append(cleaned + " ")

    def get_text(self) -> str:
        raw = "".join(self.extracted_chunks)
        # Collapse multiple spaces and newlines
        collapsed = re.sub(r"[ \t]+", " ", raw)
        collapsed = re.sub(r"\n\s*\n+", "\n\n", collapsed)
        return collapsed.strip()


class ArticleExtractor:
    """Extracts article text from web pages via trafilatura + httpx with clean fallback."""

    def __init__(
        self,
        timeout: float = 10.0,
        user_agent: str = "ContentCreationBot/1.0 (+educational pipeline)",
    ) -> None:
        self.timeout = timeout
        self.user_agent = user_agent

    def extract_from_html(self, html: str, url: str) -> Optional[ExtractedArticle]:
        """Extract main body text from raw HTML content."""
        if not html or not html.strip():
            return None

        # 1. Attempt trafilatura if installed
        try:
            import trafilatura  # type: ignore

            extracted = trafilatura.extract(
                html,
                include_comments=False,
                include_tables=True,
                output_format="txt",
                url=url,
            )
            if extracted and len(extracted.strip()) >= 60:
                title = None
                try:
                    metadata = trafilatura.extract_metadata(html)
                    if metadata and metadata.title:
                        title = metadata.title
                except Exception:
                    pass
                return ExtractedArticle(title=title, text=extracted.strip(), url=url)
        except Exception as e:
            logger.debug(
                "Trafilatura extraction skipped or failed (%s); using HTML parser.", e
            )

        # 2. Fallback to clean HTML parser
        try:
            parser = _SimpleHTMLTextExtractor()
            parser.feed(html)
            text = parser.get_text()
            if text and len(text) >= 60:
                # Extract title tag if present
                title_match = re.search(
                    r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL
                )
                title = title_match.group(1).strip() if title_match else None
                return ExtractedArticle(title=title, text=text, url=url)
        except Exception as e:
            logger.debug("HTML parser extraction failed for %s: %s", url, e)

        return None

    def extract_from_url(self, url: str) -> Optional[ExtractedArticle]:
        """Fetch article over HTTP and extract text. Handles network failures gracefully."""
        if not url or not (url.startswith("http://") or url.startswith("https://")):
            return None

        # Skip non-HTML files (e.g. raw PDF links without specialized handling)
        if url.endswith(".pdf"):
            return None

        try:
            import httpx

            headers = {
                "User-Agent": self.user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            }
            with httpx.Client(
                timeout=self.timeout, follow_redirects=True, headers=headers
            ) as client:
                response = client.get(url)
                if response.status_code == 200:
                    return self.extract_from_html(response.text, str(response.url))
                logger.debug(
                    "Article fetch returned HTTP %d for %s", response.status_code, url
                )
        except Exception as e:
            logger.debug(
                "Article fetch network error for %s (%s). Proceeding with fallback.",
                url,
                e,
            )

        return None
