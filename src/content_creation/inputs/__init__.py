"""Input adapters package for Phase 3 modular ingestion."""

from content_creation.inputs.base import InputAdapter, InputMetadata, InputStatus
from content_creation.inputs.registry import (
    InputAdapterRegistry,
    get_adapter_metadata,
    get_input_adapter,
    get_input_registry,
    is_adapter_loaded,
    list_input_adapters,
)

__all__ = [
    "InputAdapter",
    "InputMetadata",
    "InputStatus",
    "InputAdapterRegistry",
    "get_adapter_metadata",
    "get_input_adapter",
    "get_input_registry",
    "is_adapter_loaded",
    "list_input_adapters",
]

