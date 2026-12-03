"""Review contracts for editorial audit trail and decision capture."""

from datetime import datetime, timezone
from typing import Optional

from pydantic import Field

from content_creation.contracts.base import BaseContract
from content_creation.shared.enums import ReviewStatus


class ReviewDecisionContract(BaseContract):
    """Payload representing a human operator review decision."""

    schema_id: str = "contract:review_decision"
    artifact_id: str = Field(
        ..., description="Target artifact identifier (topic_id or asset_id)"
    )
    target_status: ReviewStatus = Field(..., description="Desired transition status")
    reviewer: str = Field(
        default="operator", description="Reviewer/operator identifier"
    )
    notes: Optional[str] = Field(default=None, description="Editorial review notes")


class ReviewHistoryEntryContract(BaseContract):
    """Immutable audit trail entry for editorial review actions.

    Appended to data/review_history/{topic_id}.json without modifying upstream asset files.
    """

    schema_id: str = "contract:review_history_entry"
    topic_id: str = Field(..., description="Topic identifier")
    asset_type: str = Field(
        ...,
        description="Asset type: brief, script, carousel, newsletter, thumbnail, storyboard, topic",
    )
    action: str = Field(
        ...,
        description="Review action performed, e.g. 'approve', 'reject', 'request_changes'",
    )
    previous_status: Optional[ReviewStatus] = Field(
        default=None, description="Previous review status"
    )
    new_status: ReviewStatus = Field(..., description="New review status after action")
    notes: Optional[str] = Field(default=None, description="Optional reviewer feedback")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="ISO-8601 UTC timestamp of the review action",
    )
