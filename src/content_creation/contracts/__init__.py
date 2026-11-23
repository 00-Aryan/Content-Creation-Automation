"""Canonical inter-stage contracts for Content Creation Automation."""

from content_creation.contracts.agency import (
    DirectorStoryboardContract,
    DirectorVisualCueContract,
    DomainPluginContract,
    EvaluationWeightsContract,
    GamingInputsContract,
    GamingSubmode,
    PacingCue,
    RankTier,
    RoleOverlayContract,
    SectionRevisionContract,
    SectionType,
    StrategistCritiqueContract,
    VisualCueType,
)
from content_creation.contracts.assets import (
    BaseAssetPayload,
    CarouselPayload,
    CarouselSlide,
    LinkedInPayload,
    NewsletterPayload,
    NewsletterSection,
    ShortVideoScriptPayload,
    ThumbnailPayload,
)
from content_creation.contracts.base import BaseContract
from content_creation.contracts.brief import BriefContract
from content_creation.contracts.clipper import (
    CandidateWindowContract,
    ClipCutRangeContract,
    ClipEDLContract,
    ClipLayoutPreset,
    FacecamCorner,
    TranscriptSegmentContract,
    VideoSourceContract,
)
from content_creation.contracts.content_intelligence import (
    ContentIntelligenceContract,
    ContrastPairContract,
    HookContract,
    HookType,
)
from content_creation.contracts.deduplication import (
    DeduplicatedTopicContract,
    MergedSourceRefContract,
)
from content_creation.contracts.evidence import (
    EvidenceBundle,
    EvidenceBundleContract,
    EvidenceItemContract,
)
from content_creation.contracts.manifest import ManifestAssetRef, TopicManifestContract
from content_creation.contracts.planning import (
    ScheduledPostContract,
    WeeklyCalendarContract,
)
from content_creation.contracts.ports import (
    AssetGeneratorPort,
    DeduplicationPort,
    IngestionPort,
    ManifestPort,
    PlanningPort,
    PublishingPort,
    ResearchPort,
    ScoringPort,
    StoryboardPort,
    SynthesisPort,
)
from content_creation.contracts.publishing import PublishReceiptContract
from content_creation.contracts.review import (
    ReviewDecisionContract,
    ReviewHistoryEntryContract,
)
from content_creation.contracts.score import RubricBreakdown, TopicScoreContract
from content_creation.contracts.storyboard import (
    FormatPlan,
    StoryboardContract,
    VisualStyle,
)
from content_creation.contracts.topic import TopicItemContract

__all__ = [
    "BaseContract",
    "EvaluationWeightsContract",
    "RoleOverlayContract",
    "DomainPluginContract",
    "GamingSubmode",
    "RankTier",
    "PacingCue",
    "GamingInputsContract",
    "SectionType",
    "SectionRevisionContract",
    "StrategistCritiqueContract",
    "VisualCueType",
    "DirectorVisualCueContract",
    "DirectorStoryboardContract",
    "TopicItemContract",
    "RubricBreakdown",
    "TopicScoreContract",
    "BriefContract",
    "HookType",
    "HookContract",
    "ContrastPairContract",
    "ContentIntelligenceContract",
    "VisualStyle",
    "FormatPlan",
    "StoryboardContract",
    "BaseAssetPayload",
    "ShortVideoScriptPayload",
    "CarouselSlide",
    "CarouselPayload",
    "NewsletterSection",
    "NewsletterPayload",
    "ThumbnailPayload",
    "LinkedInPayload",
    "ManifestAssetRef",
    "TopicManifestContract",
    "ScheduledPostContract",
    "WeeklyCalendarContract",
    "PublishReceiptContract",
    "ReviewDecisionContract",
    "ReviewHistoryEntryContract",
    "EvidenceItemContract",
    "EvidenceBundleContract",
    "EvidenceBundle",
    "MergedSourceRefContract",
    "DeduplicatedTopicContract",
    "ClipLayoutPreset",
    "FacecamCorner",
    "TranscriptSegmentContract",
    "VideoSourceContract",
    "CandidateWindowContract",
    "ClipCutRangeContract",
    "ClipEDLContract",
    "IngestionPort",
    "ResearchPort",
    "DeduplicationPort",
    "ScoringPort",
    "SynthesisPort",
    "StoryboardPort",
    "AssetGeneratorPort",
    "ManifestPort",
    "PlanningPort",
    "PublishingPort",
]
