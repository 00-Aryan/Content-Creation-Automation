"""Tests for the Phase 3A Lazy-Loaded Track Engine and Pinned Production Queue."""

import sys
from datetime import datetime, timezone
from typing import Any

import pytest

import content_creation.tracks.registry as track_reg
from content_creation.tracks.base import ProductionTopic, TrackMetadata, TrackPlugin
from content_creation.tracks.queue import ProductionQueueManager


def test_lazy_track_registry_no_eager_imports() -> None:
    """Verifies that inspecting the track registry does NOT import plugin modules into sys.modules."""
    # Ensure fresh state
    sys.modules.pop("content_creation.tracks.education.plugin", None)
    sys.modules.pop("content_creation.tracks.gaming.plugin", None)

    registry = track_reg.TrackRegistry()
    tracks = registry.list_tracks()

    # Both tracks must be advertised in the catalog
    track_ids = [t.id for t in tracks]
    assert "education" in track_ids
    assert "gaming" in track_ids

    # Modules must NOT be loaded in sys.modules yet
    assert "content_creation.tracks.education.plugin" not in sys.modules
    assert "content_creation.tracks.gaming.plugin" not in sys.modules


def test_lazy_loading_isolates_tracks() -> None:
    """Verifies that loading the Education track loads ONLY education, never gaming."""
    sys.modules.pop("content_creation.tracks.education.plugin", None)
    sys.modules.pop("content_creation.tracks.gaming.plugin", None)

    registry = track_reg.TrackRegistry()
    assert not registry.is_loaded("education")

    plugin = registry.load_track("education")
    assert registry.is_loaded("education")
    assert plugin.metadata.id == "education"
    assert plugin.metadata.status == "active"

    # Education is now imported, but Gaming MUST NOT be imported
    assert "content_creation.tracks.education.plugin" in sys.modules
    assert "content_creation.tracks.gaming.plugin" not in sys.modules


def test_gaming_track_stub_behavior() -> None:
    """Verifies that the gaming track stub has coming_soon status and raises on execution."""
    registry = track_reg.TrackRegistry()
    gaming_plugin = registry.load_track("gaming")

    assert gaming_plugin.metadata.id == "gaming"
    assert gaming_plugin.metadata.status == "coming_soon"

    topic = ProductionTopic(
        title="Fortnite Clip Analysis", track_id="gaming", status="pinned"
    )
    with pytest.raises(NotImplementedError, match="coming_soon"):
        gaming_plugin.execute_chain(topic)


def test_production_topic_display_label_and_pinning() -> None:
    """Verifies that internal UUIDs are hidden from display_label and pinning transitions work."""
    topic = ProductionTopic(
        title="FlashAttention-3 In-Depth",
        track_id="education",
        raw_context="Paper notes on async FP8 matrix multiplications",
        status="draft",
        created_at=datetime(2026, 11, 22, 12, 0, 0, tzinfo=timezone.utc),
    )

    assert not topic.is_pinned
    assert topic.status == "draft"
    assert topic.pinned_at is None

    # Verify display string format: [Track] Title (Date)
    assert topic.display_label == "[Education] FlashAttention-3 In-Depth (2026-11-22)"
    # Ensure UUID is strictly internal and not in display_label
    assert topic.id not in topic.display_label

    # Pin topic
    topic.pin()
    assert topic.is_pinned
    assert topic.status == "pinned"
    assert topic.pinned_at is not None

    # Unpin topic
    topic.unpin()
    assert not topic.is_pinned
    assert topic.status == "draft"
    assert topic.pinned_at is None


def test_production_queue_manager_crud_and_filtering(tmp_path: Any) -> None:
    """Verifies thread-safe queue management and explicit PINNED state filtering."""
    queue_file = tmp_path / "test_queue.json"
    queue = ProductionQueueManager(persistence_path=queue_file)

    # 1. Add draft topic
    topic1 = queue.add_topic(
        title="Mamba State Space Models",
        raw_context="Linear-time sequence modeling",
        track_id="education",
    )
    assert topic1.status == "draft"

    # 2. Add pinned topic directly
    topic2 = queue.add_topic(
        title="Mixture of Depths",
        raw_context="Dynamic compute allocation",
        track_id="education",
        pinned=True,
    )
    assert topic2.status == "pinned"

    # 3. Filter by pinned topics
    pinned_topics = queue.get_pinned_topics()
    assert len(pinned_topics) == 1
    assert pinned_topics[0].id == topic2.id

    # 4. Pin topic1
    updated1 = queue.pin_topic(topic1.id)
    assert updated1.is_pinned
    assert len(queue.get_pinned_topics()) == 2

    # 5. Reload from persistence and verify state
    queue_reloaded = ProductionQueueManager(persistence_path=queue_file)
    assert len(queue_reloaded.list_topics()) == 2
    assert len(queue_reloaded.get_pinned_topics()) == 2
