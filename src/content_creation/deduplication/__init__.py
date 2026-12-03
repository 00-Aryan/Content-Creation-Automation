"""Semantic deduplication subsystem for Content Creation Automation."""

from content_creation.deduplication.deduplicator import SemanticDeduplicator
from content_creation.deduplication.similarity import SimilarityEngine

__all__ = [
    "SimilarityEngine",
    "SemanticDeduplicator",
]
