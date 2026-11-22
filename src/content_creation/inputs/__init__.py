"""Input adapters package for Phase 3 modular ingestion."""

from content_creation.inputs.base import InputAdapter, InputMetadata, InputStatus
from content_creation.inputs.manual import ManualInputAdapter
from content_creation.inputs.registry import (
    InputAdapterRegistry,
    get_adapter_metadata,
    get_input_adapter,
    get_input_registry,
    is_adapter_loaded,
    list_input_adapters,
)
from content_creation.inputs.rss import RssInputAdapter

__all__ = [
    "InputAdapter",
    "InputMetadata",
    "InputStatus",
    "InputAdapterRegistry",
    "ManualInputAdapter",
    "RssInputAdapter",
    "get_adapter_metadata",
    "get_input_adapter",
    "get_input_registry",
    "is_adapter_loaded",
    "list_input_adapters",
]
