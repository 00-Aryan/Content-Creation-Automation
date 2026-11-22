"""Base contract definitions for pipeline inter-stage payloads."""

from datetime import datetime, timezone
from typing import Any, Union
from pydantic import BaseModel, ConfigDict, Field


class BaseContract(BaseModel):
    """Canonical base contract for all inter-stage payloads."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = Field(
        default="1.0.0",
        description="Semantic version of the contract schema"
    )
    schema_id: str = Field(
        ...,
        description="Identifier of schema type, e.g. 'contract:topic_item'"
    )
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="UTC creation timestamp as ISO-8601 string"
    )
