"""Asset artifact payload contracts (Stage 6 Generators -> Stage 7 Manifest)."""

from typing import List, Literal, Optional

from pydantic import Field

from content_creation.contracts.base import BaseContract
from content_creation.shared.enums import ReviewStatus


class BaseAssetPayload(BaseContract):
    """Polymorphic base for all generated content draft payloads."""

    schema_id: str = "contract:asset_payload"
    topic_id: str = Field(...)
    format_type: str = Field(...)
    review_status: ReviewStatus = Field(default=ReviewStatus.DRAFT)
    review_notes: Optional[str] = None
    character_count: int = Field(default=0, ge=0)


class ShortVideoScriptPayload(BaseAssetPayload):
    schema_id: str = "contract:script_payload"
    format_type: Literal["short_video"] = "short_video"
    hook_segment: str = Field(...)
    body_segment: str = Field(...)
    cta_segment: str = Field(...)
    estimated_duration_seconds: int = Field(default=60, ge=15, le=90)
    audio_cues: List[str] = Field(default_factory=list)


class CarouselSlide(BaseContract):
    schema_id: str = "contract:carousel_slide"
    slide_number: int = Field(..., ge=1)
    slide_title: str = Field(...)
    slide_text: str = Field(...)
    visual_prompt: str = Field(...)


class CarouselPayload(BaseAssetPayload):
    schema_id: str = "contract:carousel_payload"
    format_type: Literal["carousel"] = "carousel"
    slides: List[CarouselSlide] = Field(..., min_length=1, max_length=15)
    cover_hook: str = Field(...)
    final_cta: str = Field(...)


class NewsletterSection(BaseContract):
    schema_id: str = "contract:newsletter_section"
    heading: str = Field(...)
    content: str = Field(...)


class NewsletterPayload(BaseAssetPayload):
    schema_id: str = "contract:newsletter_payload"
    format_type: Literal["newsletter"] = "newsletter"
    subject_line: str = Field(...)
    preview_text: str = Field(...)
    sections: List[NewsletterSection] = Field(default_factory=list)
    takeaway_box: str = Field(default="")


class ThumbnailPayload(BaseAssetPayload):
    schema_id: str = "contract:thumbnail_payload"
    format_type: Literal["thumbnail"] = "thumbnail"
    visual_description: str = Field(...)
    overlay_text: str = Field(..., max_length=100)
    color_palette: List[str] = Field(default_factory=list)
    aspect_ratio: str = Field(default="16:9")


class LinkedInPayload(BaseAssetPayload):
    schema_id: str = "contract:linkedin_payload"
    format_type: Literal["linkedin"] = "linkedin"
    hook: str = Field(...)
    body: str = Field(...)
    key_takeaways: List[str] = Field(default_factory=list)
    cta: str = Field(...)
    suggested_hashtags: List[str] = Field(default_factory=list)
