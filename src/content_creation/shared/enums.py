"""Shared enumerations used across all content domains."""

from enum import Enum


class ReviewStatus(str, Enum):
    """Review state machine for all content artifacts."""

    DRAFT = "draft"
    NEEDS_REVIEW = "needs_review"
    REVIEWED = "reviewed"
    APPROVED = "approved"
    REJECTED = "rejected"


class TopicStatus(str, Enum):
    """Possible lifecycle statuses for a TopicItem."""

    RAW = "raw"
    STAGED = "staged"
    SCORED = "scored"
    APPROVED = "approved"
    REJECTED = "rejected"
    REVIEW = "review"


class TopicCategory(str, Enum):
    """Categories for topics as defined in Week 1 schema."""

    PAPER = "paper"
    REPO = "repo"
    RELEASE = "release"
    CONCEPT = "concept"
    NEWS = "news"
    TOOL = "tool"
    UNKNOWN = "unknown"
