"""State schemas and reducers for Stages 3-7 LangGraph workflow."""

import operator
from typing import Annotated, Any, Dict, List, Literal, Optional, TypedDict, Union

from pydantic import BaseModel, Field

from content_creation.contracts.brief import BriefContract
from content_creation.contracts.content_intelligence import ContentIntelligenceContract
from content_creation.contracts.evidence import EvidenceBundleContract
from content_creation.contracts.score import TopicScoreContract
from content_creation.contracts.storyboard import FormatPlan, StoryboardContract
from content_creation.contracts.topic import TopicItemContract

RESET_ASSETS: str = "__RESET__"


def reduce_assets(
    current: Optional[List[Dict[str, Any]]],
    update: Optional[Union[List[Dict[str, Any]], str]],
) -> List[Dict[str, Any]]:
    """Reducer for generated_assets supporting both fan-out appending and clean loopback resets.

    - If update is '__RESET__' or an explicit empty list [], returns an empty list.
    - If update is a list of asset dicts from workers, appends to the current list.
    """
    if update == RESET_ASSETS:
        return []
    if isinstance(update, list):
        if not update:  # Explicit empty list signals a reset on loopback
            return []
        return (current or []) + update
    return current or []


class CriticVerdict(BaseModel):
    """Quality evaluation verdict from Stage 3 Critic check."""

    passed: bool = Field(..., description="Whether artifact passed quality rubric")
    score: float = Field(
        default=1.0, ge=0.0, le=1.0, description="Quality rubric score (0.0 to 1.0)"
    )
    feedback: str = Field(default="", description="Detailed rationale or critique")
    suggested_improvements: List[str] = Field(
        default_factory=list, description="Targeted improvement suggestions"
    )


class ProductionGraphState(TypedDict, total=False):
    """Primary state schema for Stages 3-7 LangGraph execution."""

    # Stage 1-2 Source Inputs
    topic_id: str
    topic_item: Optional[TopicItemContract]
    topic_score: Optional[TopicScoreContract]
    evidence_bundle: Optional[EvidenceBundleContract]

    # Stage 3 Synthesis & Critic Loop
    brief: Optional[BriefContract]
    stage3_critic_verdict: Optional[CriticVerdict]
    revision_count: int
    revision_notes: Annotated[List[str], operator.add]
    operator_instruction: Optional[str]

    # Stage 4 Content Intelligence
    content_intelligence: Optional[ContentIntelligenceContract]

    # Stage 5 Storyboard & Human Gate
    storyboard: Optional[StoryboardContract]
    active_formats: List[str]
    stage5_approved: Optional[bool]

    # Stage 6 Asset Generation (Fan-out Reducer with loopback reset support)
    generated_assets: Annotated[List[Dict[str, Any]], reduce_assets]

    # Stage 7 Review Gate & Audit Trail
    stage7_verdict: Optional[Literal["approved", "revised", "rejected"]]
    review_history: Annotated[List[Dict[str, Any]], operator.add]
    manifest_ready: bool

    # Execution Meta
    current_stage: str
    error: Optional[str]


class AssetWorkerState(TypedDict, total=False):
    """Worker input payload dispatched via Send() for single asset generation."""

    topic_id: str
    format_name: str
    format_plan: FormatPlan
    brief: Optional[BriefContract]
    content_intelligence: Optional[ContentIntelligenceContract]
    storyboard: Optional[StoryboardContract]
