"""Topic score contract representing explicit rubric breakdown and evaluation."""

from typing import List, Optional

from pydantic import Field

from content_creation.contracts.base import BaseContract


class RubricBreakdown(BaseContract):
    """Explicit rubric score breakdown per evaluation criteria."""

    schema_id: str = "contract:rubric_breakdown"
    student_usefulness: float = Field(
        default=0.0, ge=0.0, le=100.0, description="Educational usefulness score"
    )
    novelty: float = Field(
        default=0.0, ge=0.0, le=100.0, description="Novelty & recency score"
    )
    credibility: float = Field(
        default=0.0, ge=0.0, le=100.0, description="Source credibility score"
    )
    explainability: float = Field(
        default=0.0, ge=0.0, le=100.0, description="Conceptual explainability score"
    )
    hook_potential: float = Field(
        default=0.0, ge=0.0, le=100.0, description="Virality & hook potential score"
    )


class TopicScoreContract(BaseContract):
    """Canonical TopicScore contract (Stage 2 Scoring -> Stage 3 Synthesis).

    Carries explicit rubric breakdown and decision metadata linked by topic_id.
    """

    schema_id: str = "contract:topic_score"
    topic_id: str = Field(
        ..., description="Topic identifier matching TopicItemContract.id"
    )
    composite_score: float = Field(
        ..., ge=0.0, le=100.0, description="Weighted composite score"
    )
    sub_scores: RubricBreakdown = Field(..., description="Rubric evaluation sub-scores")
    rationale: str = Field(
        default="", description="Evaluation rationale explaining score assignments"
    )
    decision: str = Field(default="scored", description="'scored' or 'rejected'")
    scoring_version: str = Field(
        default="1.0.0", description="Hash or version of scoring rules used"
    )
    rules_fired: List[str] = Field(
        default_factory=list, description="List of rule identifiers triggered"
    )

    @classmethod
    def from_scored_topic_item(cls, item: object) -> "TopicScoreContract":
        """Build TopicScoreContract from a ScoredTopicItem."""
        sub_scores = RubricBreakdown(
            student_usefulness=float(getattr(item, "student_usefulness_score", 0.0)),
            novelty=float(getattr(item, "novelty_score", 0.0)),
            credibility=float(getattr(item, "credibility_score", 0.0)),
            explainability=float(getattr(item, "explainability_score", 0.0)),
            hook_potential=float(getattr(item, "hook_potential_score", 0.0)),
        )
        composite = float(
            getattr(item, "priority_score", getattr(item, "quality_score", 0.0))
        )
        return cls(
            topic_id=getattr(item, "id"),
            composite_score=round(composite, 2),
            sub_scores=sub_scores,
            rationale=str(
                getattr(item, "metadata", {}).get("rationale", "")
                if hasattr(getattr(item, "metadata", None), "get")
                else ""
            ),
            decision="scored" if composite >= 0 else "rejected",
            scoring_version="1.0.0",
            rules_fired=list(getattr(item, "scoring_rules_fired", [])),
        )
