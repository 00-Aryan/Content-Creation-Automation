"""Tests for Phase 3A Lazy Input Adapters and Normalization."""

import sys
import pytest

from content_creation.inputs.manual import ManualInputAdapter
import content_creation.inputs.registry as input_reg
from content_creation.inputs.rss import RssInputAdapter


def test_lazy_input_registry_no_eager_imports() -> None:
    """Verifies that listing input adapters does NOT eagerly import adapter implementations."""
    sys.modules.pop("content_creation.inputs.manual", None)
    sys.modules.pop("content_creation.inputs.rss", None)

    registry = input_reg.InputAdapterRegistry()
    adapters = registry.list_adapters()

    adapter_ids = [a.id for a in adapters]
    assert "manual" in adapter_ids
    assert "rss" in adapter_ids

    assert "content_creation.inputs.manual" not in sys.modules
    assert "content_creation.inputs.rss" not in sys.modules


def test_lazy_loading_isolates_adapters() -> None:
    """Verifies that requesting manual adapter imports only manual, leaving RSS unloaded."""
    sys.modules.pop("content_creation.inputs.manual", None)
    sys.modules.pop("content_creation.inputs.rss", None)

    registry = input_reg.InputAdapterRegistry()
    adapter = registry.get_adapter("manual")

    assert adapter.metadata.id == "manual"
    assert adapter.metadata.status == "active"

    assert "content_creation.inputs.manual" in sys.modules
    assert "content_creation.inputs.rss" not in sys.modules


def test_manual_input_adapter_normalization() -> None:
    """Verifies that ManualInputAdapter cleanly normalizes titles, notes, and URLs."""
    adapter = ManualInputAdapter()

    topic = adapter.normalize_to_topic(
        title="  DeepSeek-R1 Architecture Breakdown  ",
        raw_context="DeepSeek-R1 uses reinforcement learning without supervised warm-up.",
        url="https://arxiv.org/abs/2501.12948",
        track_id="education",
    )

    assert topic.title == "DeepSeek-R1 Architecture Breakdown"
    assert topic.track_id == "education"
    assert topic.source_type == "manual"
    assert "arxiv.org" in topic.tags
    assert "manual" in topic.tags
    assert topic.status == "draft"
    assert not topic.is_pinned


def test_manual_input_adapter_validation_failures() -> None:
    """Verifies that empty titles or context raise clear ValueError exceptions."""
    adapter = ManualInputAdapter()

    with pytest.raises(ValueError, match="title cannot be empty"):
        adapter.normalize_to_topic(title="", raw_context="Valid notes")

    with pytest.raises(ValueError, match="context/notes cannot be empty"):
        adapter.normalize_to_topic(title="Valid Title", raw_context="   ")


def test_rss_input_adapter_deferred_behavior() -> None:
    """Verifies that the RSS input adapter is marked deferred and raises NotImplementedError."""
    adapter = RssInputAdapter()
    assert adapter.metadata.id == "rss"
    assert adapter.metadata.status == "deferred"

    with pytest.raises(NotImplementedError, match="deferred to Stage 3B"):
        adapter.normalize_to_topic(title="Feed Item", raw_context="Feed description")
