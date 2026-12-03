"""Similarity engine providing local embeddings with deterministic lexical fallback."""

import logging
import math
import re
from typing import List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

# Basic English stopwords to prevent noise in lexical similarity
STOPWORDS: Set[str] = {
    "a",
    "about",
    "above",
    "after",
    "again",
    "against",
    "all",
    "am",
    "an",
    "and",
    "any",
    "are",
    "aren't",
    "as",
    "at",
    "be",
    "because",
    "been",
    "before",
    "being",
    "below",
    "between",
    "both",
    "but",
    "by",
    "can't",
    "cannot",
    "could",
    "couldn't",
    "did",
    "didn't",
    "do",
    "does",
    "doesn't",
    "doing",
    "don't",
    "down",
    "during",
    "each",
    "few",
    "for",
    "from",
    "further",
    "had",
    "hadn't",
    "has",
    "hasn't",
    "have",
    "haven't",
    "having",
    "he",
    "he'd",
    "he'll",
    "he's",
    "her",
    "here",
    "here's",
    "hers",
    "herself",
    "him",
    "himself",
    "his",
    "how",
    "how's",
    "i",
    "i'd",
    "i'll",
    "i'm",
    "i've",
    "if",
    "in",
    "into",
    "is",
    "isn't",
    "it",
    "it's",
    "its",
    "itself",
    "let's",
    "me",
    "more",
    "most",
    "mustn't",
    "my",
    "myself",
    "no",
    "nor",
    "not",
    "of",
    "off",
    "on",
    "once",
    "only",
    "or",
    "other",
    "ought",
    "our",
    "ours",
    "ourselves",
    "out",
    "over",
    "own",
    "same",
    "shan't",
    "she",
    "she'd",
    "she'll",
    "she's",
    "should",
    "shouldn't",
    "so",
    "some",
    "such",
    "than",
    "that",
    "that's",
    "the",
    "their",
    "theirs",
    "them",
    "themselves",
    "then",
    "there",
    "there's",
    "these",
    "they",
    "they'd",
    "they'll",
    "they're",
    "they've",
    "this",
    "those",
    "through",
    "to",
    "too",
    "under",
    "until",
    "up",
    "very",
    "was",
    "wasn't",
    "we",
    "we'd",
    "we'll",
    "we're",
    "we've",
    "were",
    "weren't",
    "what",
    "what's",
    "when",
    "when's",
    "where",
    "where's",
    "which",
    "while",
    "who",
    "who's",
    "whom",
    "why",
    "why's",
    "with",
    "won't",
    "would",
    "wouldn't",
    "you",
    "you'd",
    "you'll",
    "you're",
    "you've",
    "your",
    "yours",
    "yourself",
    "yourselves",
}


def _canonicalize_url(url: Optional[str]) -> Optional[str]:
    """Extract canonical URL pattern (e.g. arXiv ID, clean domain + path)."""
    if not url:
        return None
    cleaned = url.strip().lower()
    # Canonicalize arXiv URLs (abs vs pdf)
    arxiv_match = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", cleaned)
    if arxiv_match:
        return f"arxiv:{arxiv_match.group(1)}"
    # Strip protocol, query strings, and trailing slash
    cleaned = re.sub(r"^https?://", "", cleaned)
    cleaned = cleaned.split("?")[0].rstrip("/")
    return cleaned


def _light_stem(word: str) -> str:
    """Deterministic light suffix normalization for English nouns/verbs."""
    w = word.lower()
    if w.endswith("ing") and len(w) > 5:
        return w[:-3]
    if w.endswith("ed") and len(w) > 4:
        return w[:-2]
    if w.endswith("es") and len(w) > 4:
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        return w[:-1]
    return w


def _tokenize(text: str) -> List[str]:
    """Tokenize alphanumeric words, normalize separators (hyphens/dots), lowercase, and filter stopwords."""
    cleaned = re.sub(r"[\-_/.:,()\[\]'\"`]", " ", text.lower())
    words = re.findall(r"\b[a-z0-9]{2,}\b", cleaned)
    return [_light_stem(w) for w in words if w not in STOPWORDS]


def _get_char_trigrams(text: str) -> Set[str]:
    """Build character 3-grams for robust sub-word / compound entity matching."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    if len(cleaned) < 3:
        return {cleaned} if cleaned else set()
    return {cleaned[i : i + 3] for i in range(len(cleaned) - 2)}


def _cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    """Compute cosine similarity between two numeric vectors."""
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class SimilarityEngine:
    """Lightweight similarity engine using fastembed or deterministic lexical fallback."""

    def __init__(
        self,
        embedding_model_name: str = "BAAI/bge-small-en-v1.5",
        enable_embeddings: bool = True,
    ) -> None:
        self.embedding_model_name = embedding_model_name
        self.enable_embeddings = enable_embeddings
        self._embedder = None
        self._embedding_failed = False

    def _get_embedder(self):
        """Lazily load fastembed model if available, falling back gracefully on failure."""
        if not self.enable_embeddings or self._embedding_failed:
            return None
        if self._embedder is None:
            try:
                from fastembed import TextEmbedding  # type: ignore

                self._embedder = TextEmbedding(model_name=self.embedding_model_name)
            except Exception as e:
                logger.info(
                    "Fastembed unavailable or offline (%s); using deterministic lexical fallback.",
                    e,
                )
                self._embedding_failed = True
                self._embedder = None
        return self._embedder

    def compute_lexical_similarity(self, text_a: str, text_b: str) -> float:
        """Deterministic, zero-dependency token and n-gram similarity.

        Combines token Jaccard similarity, overlap coefficient, and character trigrams.
        """
        if text_a.strip().lower() == text_b.strip().lower():
            return 1.0

        tokens_a = _tokenize(text_a)
        tokens_b = _tokenize(text_b)

        if not tokens_a or not tokens_b:
            return 0.0

        set_a = set(tokens_a)
        set_b = set(tokens_b)

        intersection = set_a & set_b
        union = set_a | set_b

        if not union:
            return 0.0

        jaccard = len(intersection) / len(union)
        min_len = min(len(set_a), len(set_b))
        overlap = len(intersection) / min_len if min_len > 0 else 0.0

        # Character trigrams for compound words (e.g. 'deepseek-v3' vs 'deepseek v3')
        trigrams_a = _get_char_trigrams(text_a)
        trigrams_b = _get_char_trigrams(text_b)
        if trigrams_a and trigrams_b:
            tri_inter = trigrams_a & trigrams_b
            tri_union = trigrams_a | trigrams_b
            tri_sim = len(tri_inter) / len(tri_union) if tri_union else 0.0
        else:
            tri_sim = 0.0

        # Weighted blend: high containment/overlap strongly indicates duplicate stories
        score = 0.70 * overlap + 0.20 * jaccard + 0.10 * tri_sim
        return round(float(min(1.0, max(0.0, score))), 4)

    def compute_similarity(
        self,
        text_a: str,
        text_b: str,
        url_a: Optional[str] = None,
        url_b: Optional[str] = None,
    ) -> float:
        """Compute similarity score between two topics (0.0 to 1.0).

        Checks canonical URL match first, then a blend of local embeddings and
        lexical evidence, then lexical alone. Embedding cosine scores alone are
        too generous (unrelated ML papers routinely score ~0.65), so they are
        blended with a deterministic lexical signal before thresholding.
        """
        # 1. Canonical URL match check
        canon_a = _canonicalize_url(url_a)
        canon_b = _canonicalize_url(url_b)
        if canon_a and canon_b and canon_a == canon_b:
            return 1.0

        # 2. Embedding check if available
        embedder = self._get_embedder()
        if embedder is not None:
            try:
                embeddings = list(embedder.embed([text_a, text_b]))
                if len(embeddings) >= 2:
                    emb_sim = _cosine_similarity(
                        list(embeddings[0]), list(embeddings[1])
                    )
                    lexical_sim = self.compute_lexical_similarity(text_a, text_b)
                    blended = 0.5 * emb_sim + 0.5 * lexical_sim
                    return round(float(min(1.0, max(0.0, blended))), 4)
            except Exception as e:
                logger.debug(
                    "Embedding inference failed (%s); using lexical fallback.", e
                )

        # 3. Deterministic lexical fallback
        return self.compute_lexical_similarity(text_a, text_b)
