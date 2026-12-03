"""Planning & calendar contracts (Stage 9 Planning -> Stage 10 Dry Run)."""

from typing import List, Literal

from pydantic import Field

from content_creation.contracts.base import BaseContract


class ScheduledPostContract(BaseContract):
    schema_id: str = "contract:scheduled_post"
    post_id: str = Field(...)
    day_of_week: int = Field(..., ge=1, le=7)
    scheduled_iso_date: str = Field(...)
    topic_id: str = Field(...)
    format_type: str = Field(..., description="Target format type")
    asset_path: str = Field(default="")
    platform_target: str = Field(default="linkedin")


class WeeklyCalendarContract(BaseContract):
    schema_id: str = "contract:weekly_calendar"
    calendar_id: str = Field(..., description="e.g. 'cal_2026_w24'")
    iso_year: int = Field(...)
    iso_week: int = Field(...)
    posts: List[ScheduledPostContract] = Field(default_factory=list)
    diversity_score: float = Field(default=1.0, ge=0.0, le=1.0)
