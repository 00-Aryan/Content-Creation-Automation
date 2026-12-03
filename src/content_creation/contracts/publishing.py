"""Publishing and receipt contracts (Stage 11 Publishing -> Stage 12 Analytics)."""

from typing import Dict, Literal

from pydantic import Field

from content_creation.contracts.base import BaseContract


class PublishReceiptContract(BaseContract):
    schema_id: str = "contract:publish_receipt"
    receipt_id: str = Field(...)
    post_id: str = Field(...)
    platform: str = Field(...)
    external_post_id: str = Field(...)
    external_url: str = Field(...)
    published_at: str = Field(...)
    status: Literal["success", "failed", "pending_verification"] = "success"
    raw_response_metadata: Dict[str, str] = Field(default_factory=dict)
