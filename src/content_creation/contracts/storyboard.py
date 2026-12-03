"""Storyboard contract with extensible per-format planning."""

from datetime import datetime, timezone
from typing import Dict, List, Literal, Optional

from pydantic import Field

from content_creation.contracts.base import BaseContract
from content_creation.shared.enums import ReviewStatus

VisualStyle = Literal[
    "clean_minimal",
    "bold_typographic",
    "diagram_overlay",
    "metaphor_illustration",
]


class FormatPlan(BaseContract):
    """Execution plan for a specific content format."""

    schema_id: str = "contract:format_plan"
    format_type: str = Field(
        ...,
        description="Format name, e.g. 'short_video', 'carousel', 'newsletter', 'linkedin', 'gaming_clip'",
    )
    hook: str = Field(default="", description="Specific hook text for this format")
    cta: str = Field(default="", description="Specific call-to-action for this format")
    allocated_claims: List[str] = Field(
        default_factory=list, description="Claim statements allocated to this format"
    )


class StoryboardContract(BaseContract):
    """Canonical Storyboard contract (Stage 5 Storyboard -> Stage 6 Generators).

    Supports extensible per-format blueprints via `formats: Dict[str, FormatPlan]`.
    """

    schema_id: str = "contract:storyboard"
    topic_id: str = Field(..., description="Topic identifier")
    formats: Dict[str, FormatPlan] = Field(
        default_factory=dict, description="Format-keyed execution blueprints"
    )
    visual_style: VisualStyle = Field(
        default="clean_minimal", description="Primary visual style"
    )
    visual_metaphor: str = Field(
        default="", description="Visual metaphor anchoring the concept"
    )
    review_status: ReviewStatus = Field(
        default=ReviewStatus.DRAFT, description="Editorial review status"
    )
    review_notes: Optional[str] = Field(default=None, description="Reviewer feedback")
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="Generation timestamp",
    )
    formats_planned: List[str] = Field(
        default_factory=list, description="Ordered list of target format types"
    )

    def get_format_plan(self, format_type: str) -> Optional[FormatPlan]:
        """Retrieve the FormatPlan for a given format type."""
        return self.formats.get(format_type)

    def with_format_plan(self, format_plan: FormatPlan) -> "StoryboardContract":
        """Return a new StoryboardContract with the given FormatPlan added or replaced."""
        updated_formats = dict(self.formats)
        updated_formats[format_plan.format_type] = format_plan
        planned = list(self.formats_planned)
        if format_plan.format_type not in planned:
            planned.append(format_plan.format_type)
        return StoryboardContract(
            contract_version=self.contract_version,
            schema_id=self.schema_id,
            created_at=self.created_at,
            topic_id=self.topic_id,
            formats=updated_formats,
            visual_style=self.visual_style,
            visual_metaphor=self.visual_metaphor,
            review_status=self.review_status,
            review_notes=self.review_notes,
            generated_at=self.generated_at,
            formats_planned=planned,
        )
