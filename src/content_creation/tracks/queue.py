"""Explicit Pinned Production Queue manager.

Maintains staged and pinned production topics. Enforces that only topics with
an explicit PINNED status can enter the downstream creative generation chain.
Internal UUIDs are preserved for persistence while user interfaces display
the clean human-readable pattern: [Track] Title (Date).
"""

import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from content_creation.tracks.base import ProductionTopic, TopicQueueStatus

logger = logging.getLogger(__name__)


class ProductionQueueManager:
    """Thread-safe queue manager for production topics with atomic file persistence."""

    def __init__(self, persistence_path: Optional[Path] = None) -> None:
        self._lock = threading.Lock()
        self._topics: Dict[str, ProductionTopic] = {}
        self._persistence_path = persistence_path
        if self._persistence_path and self._persistence_path.exists():
            self._load_from_disk()

    def _load_from_disk(self) -> None:
        """Loads topics from persistent storage with UTF-8 encoding."""
        if not self._persistence_path:
            return
        try:
            content = self._persistence_path.read_text(encoding="utf-8")
            if not content.strip():
                return
            data = json.loads(content)
            for item in data:
                topic = ProductionTopic(**item)
                self._topics[topic.id] = topic
            logger.info(
                "Loaded %d production topics from %s",
                len(self._topics),
                self._persistence_path,
            )
        except Exception as e:
            logger.warning(
                "Failed to load production queue from %s: %s", self._persistence_path, e
            )

    def _save_to_disk(self) -> None:
        """Persists topics to disk atomically with UTF-8 encoding (Windows-safe)."""
        if not self._persistence_path:
            return
        try:
            self._persistence_path.parent.mkdir(parents=True, exist_ok=True)
            data = [topic.model_dump(mode="json") for topic in self._topics.values()]
            tmp_path = self._persistence_path.with_suffix(f".{uuid.uuid4().hex}.tmp")
            tmp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            os.replace(tmp_path, self._persistence_path)
        except Exception as e:
            logger.warning(
                "Failed to persist production queue to %s: %s",
                self._persistence_path,
                e,
            )

    def add_topic(
        self,
        title: str,
        raw_context: str,
        track_id: str = "education",
        source_type: str = "manual",
        tags: Optional[List[str]] = None,
        pinned: bool = False,
    ) -> ProductionTopic:
        """Creates and stores a new production topic. Defaults to draft status unless pinned=True."""
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Topic title cannot be empty.")

        status: TopicQueueStatus = "pinned" if pinned else "draft"
        topic = ProductionTopic(
            title=clean_title,
            track_id=track_id.strip().lower(),
            source_type=source_type.strip().lower(),
            raw_context=raw_context.strip(),
            tags=tags or [],
            status=status,
            pinned_at=datetime.now(timezone.utc) if pinned else None,
        )
        with self._lock:
            self._topics[topic.id] = topic
            self._save_to_disk()
        logger.info(
            "Enqueued topic '%s' (status: %s)", topic.display_label, topic.status
        )
        return topic

    def get_topic(self, topic_id: str) -> Optional[ProductionTopic]:
        """Returns topic by ID or None."""
        with self._lock:
            return self._topics.get(topic_id)

    def list_topics(
        self,
        track_id: Optional[str] = None,
        status: Optional[TopicQueueStatus] = None,
    ) -> List[ProductionTopic]:
        """Lists topics filtered by track_id or status, sorted newest first."""
        with self._lock:
            topics = list(self._topics.values())

        if track_id:
            topics = [t for t in topics if t.track_id == track_id.lower()]
        if status:
            topics = [t for t in topics if t.status == status]

        return sorted(topics, key=lambda t: t.created_at, reverse=True)

    def get_pinned_topics(
        self, track_id: Optional[str] = None
    ) -> List[ProductionTopic]:
        """Convenience method to retrieve only PINNED topics ready for LLM generation."""
        return self.list_topics(track_id=track_id, status="pinned")

    def pin_topic(self, topic_id: str) -> ProductionTopic:
        """Transitions a topic to PINNED status, allowing it to enter the creative chain."""
        with self._lock:
            topic = self._topics.get(topic_id)
            if not topic:
                raise KeyError(f"Topic {topic_id} not found in production queue.")
            topic.pin()
            self._save_to_disk()
            logger.info("Topic pinned: '%s'", topic.display_label)
            return topic

    def unpin_topic(self, topic_id: str) -> ProductionTopic:
        """Transitions a topic back to DRAFT status."""
        with self._lock:
            topic = self._topics.get(topic_id)
            if not topic:
                raise KeyError(f"Topic {topic_id} not found in production queue.")
            topic.unpin()
            self._save_to_disk()
            logger.info("Topic unpinned: '%s'", topic.display_label)
            return topic

    def remove_topic(self, topic_id: str) -> bool:
        """Removes a topic from the queue."""
        with self._lock:
            removed = self._topics.pop(topic_id, None) is not None
            if removed:
                self._save_to_disk()
            return removed

    def clear(self) -> None:
        """Clears all topics in memory and removes persistence file if present."""
        with self._lock:
            self._topics.clear()
            if self._persistence_path and self._persistence_path.exists():
                try:
                    self._persistence_path.unlink()
                except OSError:
                    pass


# Default queue manager instance backed by data/production_queue.json
_default_queue_path = Path("data/production_queue.json")
_default_queue: Optional[ProductionQueueManager] = None


def get_production_queue() -> ProductionQueueManager:
    """Returns the application-wide production queue manager."""
    global _default_queue
    if _default_queue is None:
        _default_queue = ProductionQueueManager(persistence_path=_default_queue_path)
    return _default_queue
