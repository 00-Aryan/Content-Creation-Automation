"""Topic manifest contracts (Stage 7 Manifest Assembly -> Stage 8 & 9)."""

from typing import Dict, List, Literal

from pydantic import Field

from content_creation.contracts.base import BaseContract


class ManifestAssetRef(BaseContract):
    schema_id: str = "contract:manifest_asset_ref"
    format_type: str = Field(...)
    artifact_path: str = Field(...)
    review_status: str = Field(...)
    sha256_checksum: str = Field(default="")


class TopicManifestContract(BaseContract):
    schema_id: str = "contract:topic_manifest"
    topic_id: str = Field(...)
    topic_title: str = Field(...)
    source_url: str = Field(...)
    assets: Dict[str, ManifestAssetRef] = Field(default_factory=dict)
    overall_status: Literal["complete", "partial", "blocked"] = Field(...)
    blocking_reasons: List[str] = Field(default_factory=list)
    ready_for_planner: bool = Field(...)
