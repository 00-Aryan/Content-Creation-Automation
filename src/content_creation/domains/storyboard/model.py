"""Storyboard model supporting extensible per-format planning."""

from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from content_creation.contracts.storyboard import FormatPlan, StoryboardContract
from content_creation.shared.enums import ReviewStatus
from content_creation.shared.types import TopicId

VisualStyle = Literal[
    "clean_minimal",
    "bold_typographic",
    "diagram_overlay",
    "metaphor_illustration",
]


class Storyboard(BaseModel):
    """Storyboard model with extensible per-format planning."""

    topic_id: TopicId
    generated_at: str
    review_status: ReviewStatus = ReviewStatus.DRAFT
    review_notes: Optional[str] = None
    formats_planned: List[str] = Field(default_factory=list)

    # Extensible per-format plan mapping
    formats: Dict[str, FormatPlan] = Field(default_factory=dict)

    # Hooks (backward compatible with format plans)
    script_hook: str = ""
    carousel_hook: str = ""
    newsletter_hook: str = ""
    thumbnail_hook: str = ""

    # CTAs
    script_cta: str = ""
    carousel_cta: str = ""
    newsletter_cta: str = ""

    # Claims
    script_claims: List[str] = Field(default_factory=list)
    carousel_claims: List[str] = Field(default_factory=list)
    newsletter_claims: List[str] = Field(default_factory=list)

    # Visual
    visual_style: VisualStyle = "clean_minimal"
    visual_metaphor: str = ""

    def model_post_init(self, __context) -> None:
        """Synchronize legacy fields with formats dictionary."""
        if not self.formats:
            planned_set = set(self.formats_planned) if self.formats_planned else None
            if (
                self.script_hook
                or self.script_cta
                or self.script_claims
                or (planned_set and "short_video" in planned_set)
            ):
                self.formats["short_video"] = FormatPlan(
                    format_type="short_video",
                    hook=self.script_hook,
                    cta=self.script_cta,
                    allocated_claims=self.script_claims,
                )
            if (
                self.carousel_hook
                or self.carousel_cta
                or self.carousel_claims
                or (planned_set and "carousel" in planned_set)
            ):
                self.formats["carousel"] = FormatPlan(
                    format_type="carousel",
                    hook=self.carousel_hook,
                    cta=self.carousel_cta,
                    allocated_claims=self.carousel_claims,
                )
            if (
                self.newsletter_hook
                or self.newsletter_cta
                or self.newsletter_claims
                or (planned_set and "newsletter" in planned_set)
            ):
                self.formats["newsletter"] = FormatPlan(
                    format_type="newsletter",
                    hook=self.newsletter_hook,
                    cta=self.newsletter_cta,
                    allocated_claims=self.newsletter_claims,
                )
            if self.thumbnail_hook or (planned_set and "thumbnail" in planned_set):
                self.formats["thumbnail"] = FormatPlan(
                    format_type="thumbnail",
                    hook=self.thumbnail_hook,
                    cta="",
                    allocated_claims=[],
                )
        else:
            if "short_video" in self.formats:
                plan = self.formats["short_video"]
                if not self.script_hook:
                    self.script_hook = plan.hook
                if not self.script_cta:
                    self.script_cta = plan.cta
                if not self.script_claims:
                    self.script_claims = list(plan.allocated_claims)
            if "carousel" in self.formats:
                plan = self.formats["carousel"]
                if not self.carousel_hook:
                    self.carousel_hook = plan.hook
                if not self.carousel_cta:
                    self.carousel_cta = plan.cta
                if not self.carousel_claims:
                    self.carousel_claims = list(plan.allocated_claims)
            if "newsletter" in self.formats:
                plan = self.formats["newsletter"]
                if not self.newsletter_hook:
                    self.newsletter_hook = plan.hook
                if not self.newsletter_cta:
                    self.newsletter_cta = plan.cta
                if not self.newsletter_claims:
                    self.newsletter_claims = list(plan.allocated_claims)
            if "thumbnail" in self.formats:
                plan = self.formats["thumbnail"]
                if not self.thumbnail_hook:
                    self.thumbnail_hook = plan.hook

        if not self.formats_planned and self.formats:
            self.formats_planned = list(self.formats.keys())

    def add_format_plan(self, plan: FormatPlan) -> None:
        """Add or update a format plan in the storyboard."""
        self.formats[plan.format_type] = plan
        if plan.format_type not in self.formats_planned:
            self.formats_planned.append(plan.format_type)

    def get_format_plan(self, format_type: str) -> Optional[FormatPlan]:
        """Retrieve format plan for a given format type."""
        return self.formats.get(format_type)

    def to_contract(self) -> StoryboardContract:
        """Convert domain Storyboard to canonical StoryboardContract."""
        return StoryboardContract(
            topic_id=self.topic_id,
            formats=self.formats,
            visual_style=self.visual_style,
            visual_metaphor=self.visual_metaphor,
            review_status=self.review_status,
            review_notes=self.review_notes,
            generated_at=self.generated_at,
            formats_planned=self.formats_planned,
        )

    @classmethod
    def from_contract(cls, contract: StoryboardContract) -> "Storyboard":
        """Build domain Storyboard from StoryboardContract."""
        return cls(
            topic_id=contract.topic_id,
            generated_at=contract.generated_at,
            review_status=contract.review_status,
            review_notes=contract.review_notes,
            formats_planned=list(contract.formats_planned),
            formats=dict(contract.formats),
            visual_style=contract.visual_style,
            visual_metaphor=contract.visual_metaphor,
        )
