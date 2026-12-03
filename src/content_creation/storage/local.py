"""Local file system storage for raw and staged data."""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import ValidationError

from content_creation.contracts.evidence import EvidenceBundleContract
from content_creation.contracts.review import ReviewHistoryEntryContract
from content_creation.contracts.score import TopicScoreContract
from content_creation.domains.brief.repository import BriefRepository
from content_creation.domains.carousel.repository import CarouselRepository
from content_creation.domains.content_intelligence import (
    ContentIntelligence,
    ContentIntelligenceRepository,
)
from content_creation.domains.newsletter.repository import NewsletterRepository
from content_creation.domains.script.repository import ScriptRepository
from content_creation.domains.storyboard import Storyboard, StoryboardRepository
from content_creation.domains.thumbnail.repository import ThumbnailRepository
from content_creation.models.analytics import PostAnalytics
from content_creation.models.brief import Brief
from content_creation.models.calendar import WeeklyCalendar
from content_creation.models.carousel import Carousel
from content_creation.models.dryrun import DryRunReport
from content_creation.models.manifest import TopicManifest
from content_creation.models.newsletter import Newsletter
from content_creation.models.review_history import ReviewHistoryEntry
from content_creation.models.script import Script
from content_creation.models.thumbnail import ThumbnailPrompt
from content_creation.models.topic import ScoredTopicItem, TopicItem
from content_creation.platform.storage.local_backend import LocalBackend
from content_creation.shared.enums import ReviewStatus

logger = logging.getLogger(__name__)


class LocalStorage:
    """Handles persistence of raw and staged data to the local file system."""

    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.raw_dir = base_dir / "data" / "raw"
        self.staged_dir = base_dir / "data" / "staged"
        self.scored_dir = base_dir / "data" / "scored"
        self.briefs_dir = base_dir / "data" / "briefs"
        self.scripts_dir = base_dir / "data" / "scripts"
        self.carousels_dir = base_dir / "data" / "carousels"
        self.newsletters_dir = base_dir / "data" / "newsletters"
        self.thumbnails_dir = base_dir / "data" / "thumbnails"
        self.manifests_dir = base_dir / "data" / "manifests"
        self.calendars_dir = base_dir / "data" / "calendars"
        self.dryruns_dir = base_dir / "data" / "dryruns"
        self.analytics_dir = base_dir / "data" / "analytics"
        self.content_intelligence_dir = base_dir / "data" / "content_intelligence"
        self.storyboards_dir = base_dir / "data" / "storyboards"
        self.review_history_dir = base_dir / "data" / "review_history"
        self.topic_scores_dir = base_dir / "data" / "topic_scores"
        self.evidence_bundles_dir = base_dir / "data" / "evidence_bundles"
        self.logs_dir = base_dir / "data" / "logs"

        self._backend = LocalBackend(
            base_dir=base_dir,
            directories=[
                self.raw_dir,
                self.staged_dir,
                self.scored_dir,
                self.briefs_dir,
                self.scripts_dir,
                self.carousels_dir,
                self.newsletters_dir,
                self.thumbnails_dir,
                self.manifests_dir,
                self.calendars_dir,
                self.dryruns_dir,
                self.analytics_dir,
                self.content_intelligence_dir,
                self.storyboards_dir,
                self.review_history_dir,
                self.topic_scores_dir,
                self.evidence_bundles_dir,
                self.logs_dir,
            ],
        )

        self._brief_repo = BriefRepository(directory=self.briefs_dir)
        self._script_repo = ScriptRepository(directory=self.scripts_dir)
        self._carousel_repo = CarouselRepository(directory=self.carousels_dir)
        self._newsletter_repo = NewsletterRepository(directory=self.newsletters_dir)
        self._thumbnail_repo = ThumbnailRepository(directory=self.thumbnails_dir)
        self._content_intelligence_repo = ContentIntelligenceRepository(
            directory=self.content_intelligence_dir
        )
        self._storyboard_repo = StoryboardRepository(directory=self.storyboards_dir)

    def _read_json(self, file_path: Path) -> Any:
        """Read and parse a JSON file with utf-8 encoding and cp1252 fallback for Windows smart quotes (ERR-011)."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except UnicodeDecodeError as e:
            logger.warning(
                "UTF-8 decoding failed for %s (%s); falling back to cp1252",
                file_path,
                e,
            )
            with open(file_path, "r", encoding="cp1252", errors="replace") as f:
                return json.load(f)

    def save_raw(self, source_id: str, data: Any) -> None:
        """Save raw payload to data/raw/."""
        self._backend.save_raw(self.raw_dir, source_id, data)

    def exists(self, item_id: str) -> bool:
        """Check if an item already exists in staged storage."""
        return self._backend.exists(self.staged_dir, item_id)

    def scored_exists(self, item_id: str) -> bool:
        """Check if a scored item already exists in scored storage."""
        return self._backend.exists(self.scored_dir, item_id)

    def save_staged(self, item: TopicItem) -> None:
        """Save a normalized TopicItem to data/staged/.

        Uses mode 'x' for atomic creation to prevent race conditions during concurrent ingestion.
        Note: Atomic deduplication is guaranteed for writes on the same local filesystem target;
        other storage backends may require a different locking strategy.
        """
        file_path = self.staged_dir / f"{item.id}.json"
        try:
            with open(file_path, "x", encoding="utf-8") as f:
                f.write(item.model_dump_json(indent=2))
        except FileExistsError:
            # Re-raise so ingestion engine can handle it as a duplicate
            raise
        except Exception as e:
            logger.error(f"Failed to save staged item to {file_path}: {e}")

    def save_scored(self, item: ScoredTopicItem) -> None:
        """Save a scored TopicItem to data/scored/."""
        file_path = self.scored_dir / f"{item.id}.json"
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(item.model_dump_json(indent=2))
        except Exception as e:
            logger.error(f"Failed to save scored item to {file_path}: {e}")

    def save_brief(self, brief: Brief) -> Path:
        """Save brief JSON to data/briefs/{topic_id}.json"""
        return self._brief_repo.save(brief)

    def list_staged(self) -> List[TopicItem]:
        """List all staged items."""
        items = []
        for file_path in self.staged_dir.glob("*.json"):
            try:
                data = self._read_json(file_path)
                items.append(TopicItem(**data))
            except Exception as e:
                logger.warning(f"Failed to load staged item {file_path}: {e}")
        return items

    def list_scored(self) -> List[ScoredTopicItem]:
        """List all scored items."""
        items = []
        for file_path in self.scored_dir.glob("*.json"):
            try:
                data = self._read_json(file_path)
                items.append(ScoredTopicItem(**data))
            except Exception as e:
                logger.warning(f"Failed to load scored item {file_path}: {e}")
        return items

    def list_briefs(self) -> List[Brief]:
        """Load all briefs from data/briefs/ with effective review status."""
        items = self._brief_repo.list_all()
        for b in items:
            b.review_status = self.get_effective_review_status(
                "brief", b.topic_id, b.review_status
            )
            notes = self.get_effective_review_notes("brief", b.topic_id)
            if notes is not None:
                b.review_notes = notes
        return items

    def get_brief(self, topic_id: str) -> Optional[Brief]:
        """Get a specific brief by topic ID with effective review status."""
        brief = self._brief_repo.get(topic_id)
        if brief:
            brief.review_status = self.get_effective_review_status(
                "brief", topic_id, brief.review_status
            )
            notes = self.get_effective_review_notes("brief", topic_id)
            if notes is not None:
                brief.review_notes = notes
        return brief

    def save_content_intelligence(self, ci: ContentIntelligence) -> Path:
        """Save content intelligence JSON to data/content_intelligence/{topic_id}.json"""
        return self._content_intelligence_repo.save(ci)

    def list_content_intelligence(self) -> List[ContentIntelligence]:
        """Load all content intelligence artifacts from data/content_intelligence/"""
        return self._content_intelligence_repo.list_all()

    def save_storyboard(self, storyboard: Storyboard) -> Path:
        """Save storyboard JSON to data/storyboards/{topic_id}.json"""
        return self._storyboard_repo.save(storyboard)

    def get_storyboard(self, topic_id: str) -> Optional[Storyboard]:
        """Get a specific storyboard by topic ID with effective review status."""
        sb = self._storyboard_repo.get(topic_id)
        if sb:
            sb.review_status = self.get_effective_review_status(
                "storyboard", topic_id, sb.review_status
            )
            notes = self.get_effective_review_notes("storyboard", topic_id)
            if notes is not None:
                sb.review_notes = notes
        return sb

    def list_storyboards(self) -> List[Storyboard]:
        """Load all storyboards from data/storyboards/ with effective review status."""
        items = self._storyboard_repo.list_all()
        for sb in items:
            sb.review_status = self.get_effective_review_status(
                "storyboard", sb.topic_id, sb.review_status
            )
            notes = self.get_effective_review_notes("storyboard", sb.topic_id)
            if notes is not None:
                sb.review_notes = notes
        return items

    def save_script(self, script: Script) -> Path:
        """Save script JSON to data/scripts/{topic_id}.json"""
        return self._script_repo.save(script)

    def list_scripts(self) -> List[Script]:
        """Load all scripts from data/scripts/ with effective review status."""
        items = self._script_repo.list_all()
        for s in items:
            s.review_status = self.get_effective_review_status(
                "script", s.topic_id, s.review_status
            )
        return items

    def save_carousel(self, carousel: Carousel) -> Path:
        """Save carousel JSON to data/carousels/{topic_id}.json"""
        return self._carousel_repo.save(carousel)

    def list_carousels(self) -> List[Carousel]:
        """Load all carousels from data/carousels/ with effective review status."""
        items = self._carousel_repo.list_all()
        for c in items:
            c.review_status = self.get_effective_review_status(
                "carousel", c.topic_id, c.review_status
            )
        return items

    def save_newsletter(self, newsletter: Newsletter) -> Path:
        """Save newsletter JSON to data/newsletters/{topic_id}.json"""
        return self._newsletter_repo.save(newsletter)

    def list_newsletters(self) -> List[Newsletter]:
        """Load all newsletters from data/newsletters/ with effective review status."""
        items = self._newsletter_repo.list_all()
        for n in items:
            n.review_status = self.get_effective_review_status(
                "newsletter", n.topic_id, n.review_status
            )
        return items

    def save_thumbnail(self, thumbnail: ThumbnailPrompt) -> Path:
        """Save thumbnail JSON to data/thumbnails/{topic_id}.json"""
        return self._thumbnail_repo.save(thumbnail)

    def list_thumbnails(self) -> List[ThumbnailPrompt]:
        """Load all thumbnails from data/thumbnails/ with effective review status."""
        items = self._thumbnail_repo.list_all()
        for t in items:
            t.review_status = self.get_effective_review_status(
                "thumbnail", t.topic_id, t.review_status
            )
        return items

    def save_manifest(self, manifest: TopicManifest) -> Path:
        """Save manifest JSON to data/manifests/{topic_id}.json"""
        file_path = self.manifests_dir / f"{manifest.topic_id}.json"
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(manifest.model_dump_json(indent=2))
            return file_path
        except Exception as e:
            logger.error(f"Failed to save manifest to {file_path}: {e}")
            raise

    def list_manifests(self) -> List[TopicManifest]:
        """Load all manifests from data/manifests/"""
        items = []
        for file_path in self.manifests_dir.glob("*.json"):
            try:
                data = self._read_json(file_path)
                items.append(TopicManifest(**data))
            except (ValidationError, json.JSONDecodeError) as e:
                logger.warning("Failed to load manifest %s: %s", file_path.name, e)
        return items

    def save_calendar(self, calendar: WeeklyCalendar) -> Path:
        """Save calendar JSON to data/calendars/{week_start}.json"""
        file_path = self.calendars_dir / f"{calendar.week_start}.json"
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(calendar.model_dump_json(indent=2))
            return file_path
        except Exception as e:
            logger.error(f"Failed to save calendar to {file_path}: {e}")
            raise

    def list_calendars(self) -> List[WeeklyCalendar]:
        """Load all calendars from data/calendars/"""
        items = []
        for file_path in self.calendars_dir.glob("*.json"):
            try:
                data = self._read_json(file_path)
                items.append(WeeklyCalendar(**data))
            except (ValidationError, json.JSONDecodeError) as e:
                logger.warning("Failed to load calendar %s: %s", file_path.name, e)
        return items

    def save_dryrun(self, report: DryRunReport) -> Path:
        """Save dryrun JSON to data/dryruns/{week_start}.json"""
        file_path = self.dryruns_dir / f"{report.week_start}.json"
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(report.model_dump_json(indent=2))
            return file_path
        except Exception as e:
            logger.error(f"Failed to save dryrun to {file_path}: {e}")
            raise

    def list_dryruns(self) -> List[DryRunReport]:
        """Load all dryruns from data/dryruns/"""
        items = []
        for file_path in self.dryruns_dir.glob("*.json"):
            try:
                data = self._read_json(file_path)
                items.append(DryRunReport(**data))
            except (ValidationError, json.JSONDecodeError) as e:
                logger.warning("Failed to load dryrun %s: %s", file_path.name, e)
        return items

    def save_analytics(self, analytics: PostAnalytics) -> Path:
        """Save analytics JSON to data/analytics/{post_id}.json"""
        file_path = self.analytics_dir / f"{analytics.post_id}.json"
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(analytics.model_dump_json(indent=2))
            return file_path
        except Exception as e:
            logger.error(f"Failed to save analytics to {file_path}: {e}")
            raise

    def list_analytics(self) -> List[PostAnalytics]:
        """Load all analytics from data/analytics/"""
        items = []
        for file_path in self.analytics_dir.glob("*.json"):
            try:
                data = self._read_json(file_path)
                items.append(PostAnalytics(**data))
            except (ValidationError, json.JSONDecodeError) as e:
                logger.warning("Failed to load analytics %s: %s", file_path.name, e)
        return items

    def get_analytics(self, post_id: str) -> Optional[PostAnalytics]:
        """Get a specific analytics record by post_id."""
        file_path = self.analytics_dir / f"{post_id}.json"
        if not file_path.exists():
            return None

        try:
            data = self._read_json(file_path)
            return PostAnalytics(**data)
        except (ValidationError, json.JSONDecodeError) as e:
            logger.error("Failed to load analytics %s: %s", post_id, e)
            return None

    def get_staged(self, item_id: str) -> Optional[TopicItem]:
        """Get a specific staged item by ID."""
        file_path = self.staged_dir / f"{item_id}.json"
        if not file_path.exists():
            return None

        try:
            data = self._read_json(file_path)
            return TopicItem(**data)
        except Exception as e:
            logger.error(f"Failed to load staged item {file_path}: {e}")
            return None

    def get_scored(self, item_id: str) -> Optional[ScoredTopicItem]:
        """Get a specific scored item by ID.

        Supports both legacy ScoredTopicItem JSON and decoupled TopicScoreContract.
        """
        file_path = self.scored_dir / f"{item_id}.json"
        if file_path.exists():
            try:
                data = self._read_json(file_path)
                if (
                    isinstance(data, dict)
                    and data.get("schema_id") == "contract:topic_score"
                ):
                    score_contract = TopicScoreContract(**data)
                    staged = self.get_staged(item_id)
                    if staged:
                        return ScoredTopicItem(
                            **staged.model_dump(),
                            priority_score=score_contract.composite_score,
                            student_usefulness_score=score_contract.sub_scores.student_usefulness,
                            novelty_score=score_contract.sub_scores.novelty,
                            credibility_score=score_contract.sub_scores.credibility,
                            explainability_score=score_contract.sub_scores.explainability,
                            hook_potential_score=score_contract.sub_scores.hook_potential,
                            quality_score=score_contract.composite_score,
                            scoring_rules_fired=score_contract.rules_fired,
                        )
                return ScoredTopicItem(**data)
            except Exception as e:
                logger.error(f"Failed to load scored item {file_path}: {e}")
                return None

        # Fallback to decoupled topic_scores_dir
        score_contract = self.get_topic_score(item_id)
        if score_contract:
            staged = self.get_staged(item_id)
            if staged:
                return ScoredTopicItem(
                    **staged.model_dump(),
                    priority_score=score_contract.composite_score,
                    student_usefulness_score=score_contract.sub_scores.student_usefulness,
                    novelty_score=score_contract.sub_scores.novelty,
                    credibility_score=score_contract.sub_scores.credibility,
                    explainability_score=score_contract.sub_scores.explainability,
                    hook_potential_score=score_contract.sub_scores.hook_potential,
                    quality_score=score_contract.composite_score,
                    scoring_rules_fired=score_contract.rules_fired,
                )
        return None

    def save_topic_score(self, score: TopicScoreContract) -> Path:
        """Save a TopicScoreContract to data/topic_scores/{topic_id}.json."""
        file_path = self.topic_scores_dir / f"{score.topic_id}.json"
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(score.model_dump_json(indent=2))
            return file_path
        except Exception as e:
            logger.error(f"Failed to save topic score to {file_path}: {e}")
            raise

    def get_topic_score(self, topic_id: str) -> Optional[TopicScoreContract]:
        """Get a TopicScoreContract by topic ID."""
        file_path = self.topic_scores_dir / f"{topic_id}.json"
        if not file_path.exists():
            file_path = self.scored_dir / f"{topic_id}.json"
        if not file_path.exists():
            return None
        try:
            data = self._read_json(file_path)
            if (
                isinstance(data, dict)
                and data.get("schema_id") == "contract:topic_score"
            ):
                return TopicScoreContract(**data)
            legacy_item = ScoredTopicItem(**data)
            return TopicScoreContract.from_scored_topic_item(legacy_item)
        except Exception as e:
            logger.warning(f"Failed to load TopicScoreContract for {topic_id}: {e}")
            return None

    def save_evidence_bundle(self, bundle: EvidenceBundleContract) -> Path:
        """Save an EvidenceBundleContract to data/evidence_bundles/{topic_id}.json."""
        file_path = self.evidence_bundles_dir / f"{bundle.topic_id}.json"
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(bundle.model_dump_json(indent=2))
            return file_path
        except Exception as e:
            logger.error(f"Failed to save EvidenceBundle to {file_path}: {e}")
            raise

    def get_evidence_bundle(self, topic_id: str) -> Optional[EvidenceBundleContract]:
        """Load an EvidenceBundleContract by topic ID."""
        file_path = self.evidence_bundles_dir / f"{topic_id}.json"
        if not file_path.exists():
            return None
        try:
            data = self._read_json(file_path)
            if isinstance(data, dict):
                return EvidenceBundleContract(**data)
            return None
        except Exception as e:
            logger.warning(f"Failed to load EvidenceBundle for {topic_id}: {e}")
            return None

    def list_evidence_bundles(self) -> List[EvidenceBundleContract]:
        """List all saved EvidenceBundleContract objects."""
        bundles = []
        for file_path in self.evidence_bundles_dir.glob("*.json"):
            try:
                data = self._read_json(file_path)
                if isinstance(data, dict):
                    bundles.append(EvidenceBundleContract(**data))
            except Exception as e:
                logger.warning(f"Failed to load EvidenceBundle {file_path}: {e}")
        return bundles

    def get_effective_review_status(
        self,
        asset_type: str,
        topic_id: str,
        fallback_status: ReviewStatus = ReviewStatus.DRAFT,
    ) -> ReviewStatus:
        """Resolve effective review status from the latest append-only review history entry.

        Falls back to initial artifact status when no review history entry exists.
        """
        history = self.get_review_history(topic_id)
        for entry in reversed(history):
            if entry.asset_type == asset_type:
                return entry.new_status
        return fallback_status

    def get_effective_review_notes(
        self,
        asset_type: str,
        topic_id: str,
    ) -> Optional[str]:
        """Resolve effective reviewer notes from the latest matching review entry."""
        history = self.get_review_history(topic_id)
        for entry in reversed(history):
            if entry.asset_type == asset_type:
                return entry.notes
        return None

    def update_asset_status(
        self, asset_type: str, topic_id: str, new_status: ReviewStatus
    ) -> bool:
        """Update review_status for an asset by appending to review history.

        Args:
            asset_type: One of brief, script, carousel, newsletter, thumbnail, storyboard
            topic_id: The topic identifier
            new_status: The new ReviewStatus to set

        Returns:
            True on success, False if asset does not exist

        Raises:
            ValueError: If asset_type is not recognized
        """
        return self.update_asset_status_with_notes(
            asset_type, topic_id, new_status, notes=None
        )

    def update_asset_status_with_notes(
        self,
        asset_type: str,
        topic_id: str,
        new_status: ReviewStatus,
        notes: Optional[str] = None,
    ) -> bool:
        """Update review_status and review_notes for an asset by appending to review history.

        Treats generated asset artifacts as immutable build outputs: the asset's
        JSON file on disk is NOT mutated. The state change is preserved in
        data/review_history/{topic_id}.json.

        Args:
            asset_type: One of brief, script, carousel, newsletter, thumbnail, storyboard
            topic_id: The topic identifier
            new_status: The new ReviewStatus to set
            notes: Optional reviewer notes

        Returns:
            True on success, False if asset does not exist

        Raises:
            ValueError: If asset_type is not recognized
        """
        asset_dirs = {
            "brief": self.briefs_dir,
            "script": self.scripts_dir,
            "carousel": self.carousels_dir,
            "newsletter": self.newsletters_dir,
            "thumbnail": self.thumbnails_dir,
            "storyboard": self.storyboards_dir,
        }

        if asset_type not in asset_dirs:
            raise ValueError(
                f"Unknown asset_type: {asset_type}. Must be one of: {list(asset_dirs.keys())}"
            )

        file_path = asset_dirs[asset_type] / f"{topic_id}.json"

        if not file_path.exists():
            logger.warning(f"Asset file not found: {file_path}")
            return False

        try:
            prev_status = self.get_effective_review_status(asset_type, topic_id)
            entry = ReviewHistoryEntry(
                topic_id=topic_id,
                asset_type=asset_type,
                action="review_transition",
                previous_status=prev_status,
                new_status=new_status,
                notes=notes,
            )
            self.save_review_history_entry(entry)
            logger.info(
                f"Appended review history for {asset_type} {topic_id}: {prev_status} -> {new_status.value}"
            )
            return True
        except Exception as e:
            logger.error(f"Failed to record review history for {file_path}: {e}")
            return False

    def save_review_history_entry(self, entry: Any) -> Path:
        """Append a review history entry to the topic's history log.

        Supports both ReviewHistoryEntry and ReviewHistoryEntryContract.

        Args:
            entry: The ReviewHistoryEntry or ReviewHistoryEntryContract to record

        Returns:
            Path to the history file
        """
        history_file = self.review_history_dir / f"{entry.topic_id}.json"

        existing: List[Dict[str, Any]] = []
        if history_file.exists():
            try:
                loaded = self._read_json(history_file)
                if isinstance(loaded, list):
                    existing = loaded
            except (json.JSONDecodeError, Exception) as e:
                logger.warning(
                    f"Failed to load existing review history for {entry.topic_id}: {e}"
                )
                existing = []

        existing.append(entry.model_dump())

        try:
            with open(history_file, "w", encoding="utf-8") as f:
                json.dump(existing, f, indent=2)
            return history_file
        except Exception as e:
            logger.error(f"Failed to save review history for {entry.topic_id}: {e}")
            raise

    def get_review_history(self, topic_id: str) -> List[ReviewHistoryEntry]:
        """Load all review history entries for a topic.

        Args:
            topic_id: The topic identifier

        Returns:
            List of review history entries, ordered oldest to newest
        """
        history_file = self.review_history_dir / f"{topic_id}.json"
        if not history_file.exists():
            return []

        try:
            data = self._read_json(history_file)
            return [ReviewHistoryEntry(**entry) for entry in data]
        except (json.JSONDecodeError, Exception) as e:
            logger.error(f"Failed to load review history for {topic_id}: {e}")
            return []

    def get_review_history_contracts(
        self, topic_id: str
    ) -> List[ReviewHistoryEntryContract]:
        """Load all review history entries as immutable ReviewHistoryEntryContract instances."""
        history_file = self.review_history_dir / f"{topic_id}.json"
        if not history_file.exists():
            return []

        try:
            data = self._read_json(history_file)
            return [ReviewHistoryEntryContract(**entry) for entry in data]
        except Exception as e:
            logger.error(f"Failed to load review history contracts for {topic_id}: {e}")
            return []
