"""Educational Brief contract."""

from typing import List, Optional

from pydantic import Field, field_validator

from content_creation.contracts.base import BaseContract
from content_creation.shared.enums import ReviewStatus


class BriefContract(BaseContract):
    """Canonical Brief contract (Stage 3 Brief Synthesis -> Stage 4 & 5)."""

    schema_id: str = "contract:brief"
    topic_id: str = Field(..., description="Topic identifier")
    source_url: str = Field(..., description="Source URL")
    why_it_matters: str = Field(
        ..., min_length=20, description="Contextual significance"
    )
    plain_english_summary: List[str] = Field(..., description="Exactly 3 bullet points")
    student_takeaway: str = Field(
        ..., min_length=15, description="Core educational takeaway"
    )
    analogy: str = Field(..., min_length=15, description="Intuitive analogy")
    limitation: str = Field(
        ..., min_length=15, description="Technical boundary/limitation"
    )
    audience_fit: str = Field(
        ..., min_length=10, description="Target educational level"
    )
    recommended_formats: List[str] = Field(
        default_factory=lambda: ["short_video", "carousel", "newsletter"],
        description="Suggested content delivery formats",
    )
    review_status: ReviewStatus = Field(default=ReviewStatus.DRAFT)
    review_notes: Optional[str] = None

    @field_validator("plain_english_summary")
    @classmethod
    def validate_summary_count(cls, v: List[str]) -> List[str]:
        if len(v) != 3:
            raise ValueError("plain_english_summary must contain exactly 3 items")
        return v
