"""Content Intelligence contract."""

from typing import List, Literal

from pydantic import Field

from content_creation.contracts.base import BaseContract

HookType = Literal["question", "bold_claim", "contrast", "statistic"]


class HookContract(BaseContract):
    """Specific hook candidate."""

    schema_id: str = "contract:hook"
    hook_text: str = Field(..., description="Hook copy")
    hook_type: HookType = Field(..., description="Hook psychological category")
    source_field: str = Field(..., description="Origin field in Brief")


class ContrastPairContract(BaseContract):
    """Before/after or conventional/counter-intuitive pair."""

    schema_id: str = "contract:contrast_pair"
    before: str = Field(..., description="Status quo / prior belief")
    after: str = Field(..., description="New perspective / outcome")


class ContentIntelligenceContract(BaseContract):
    """Canonical ContentIntelligence contract (Stage 4 CI -> Stage 5 Storyboard)."""

    schema_id: str = "contract:content_intelligence"
    topic_id: str = Field(..., description="Topic identifier")
    hooks: List[HookContract] = Field(..., min_length=1, description="Generated hooks")
    contrast_pairs: List[ContrastPairContract] = Field(default_factory=list)
    primary_emotion: str = Field(
        default="clarity",
        description="Target emotional register: awe, urgency, clarity, surprise",
    )
    counter_intuitive_angle: str = Field(default="", description="Narrative angle")
    target_personas: List[str] = Field(
        default_factory=list, description="Target audience personas"
    )
