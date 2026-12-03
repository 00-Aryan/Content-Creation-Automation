"""Stage boundary port interfaces (Protocols) for decoupled pipeline stages."""

from typing import List, Optional, Protocol

from content_creation.contracts.assets import BaseAssetPayload
from content_creation.contracts.brief import BriefContract
from content_creation.contracts.deduplication import DeduplicatedTopicContract
from content_creation.contracts.evidence import EvidenceBundleContract
from content_creation.contracts.manifest import TopicManifestContract
from content_creation.contracts.planning import WeeklyCalendarContract
from content_creation.contracts.publishing import PublishReceiptContract
from content_creation.contracts.score import TopicScoreContract
from content_creation.contracts.storyboard import StoryboardContract
from content_creation.contracts.topic import TopicItemContract


class IngestionPort(Protocol):
    def ingest_source(self, url: str, source_category: str) -> TopicItemContract: ...


class ResearchPort(Protocol):
    def enrich_topic(self, topic: TopicItemContract) -> EvidenceBundleContract: ...


class DeduplicationPort(Protocol):
    def deduplicate(
        self,
        topics: List[TopicItemContract],
        scores: Optional[dict] = None,
        threshold: float = 0.75,
    ) -> List[DeduplicatedTopicContract]: ...


class ScoringPort(Protocol):
    def score_topic(self, topic: TopicItemContract) -> TopicScoreContract: ...


class SynthesisPort(Protocol):
    def generate_brief(
        self,
        scored_topic: TopicScoreContract,
        raw_topic: TopicItemContract,
        evidence_bundle: Optional[EvidenceBundleContract] = None,
    ) -> BriefContract: ...


class StoryboardPort(Protocol):
    def generate_storyboard(self, brief: BriefContract) -> StoryboardContract: ...


class AssetGeneratorPort(Protocol):
    def generate_asset(
        self, storyboard: StoryboardContract, brief: BriefContract
    ) -> BaseAssetPayload: ...


class ManifestPort(Protocol):
    def compile_manifest(
        self, topic_id: str, assets: List[BaseAssetPayload]
    ) -> TopicManifestContract: ...


class PlanningPort(Protocol):
    def plan_weekly_calendar(
        self, manifests: List[TopicManifestContract]
    ) -> WeeklyCalendarContract: ...


class PublishingPort(Protocol):
    def publish_post(
        self, scheduled_post_id: str, asset: BaseAssetPayload
    ) -> PublishReceiptContract: ...
