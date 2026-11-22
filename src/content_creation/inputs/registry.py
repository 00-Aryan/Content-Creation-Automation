"""Lazy-loaded input adapter registry.

Resolves input adapters on demand via importlib. Adapters are NOT loaded into
sys.modules until explicitly requested by ID.
"""

from dataclasses import dataclass
import importlib
import logging
from typing import Dict, List, Optional, Type

from content_creation.inputs.base import InputAdapter, InputMetadata

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _AdapterRegistration:
    metadata: InputMetadata
    module_path: str
    class_name: str


class InputAdapterRegistry:
    """Registry managing lazy resolution of input adapters."""

    def __init__(self) -> None:
        self._catalog: Dict[str, _AdapterRegistration] = {}
        self._instances: Dict[str, InputAdapter] = {}
        self._register_default_catalog()

    def _register_default_catalog(self) -> None:
        """Populates default input adapter catalog without importing adapter modules."""
        self._catalog["manual"] = _AdapterRegistration(
            metadata=InputMetadata(
                id="manual",
                name="Manual Input",
                description="Direct operator topic entry with title, notes, bullets, and reference links",
                status="active",
                version="1.0.0",
            ),
            module_path="content_creation.inputs.manual",
            class_name="ManualInputAdapter",
        )
        self._catalog["rss"] = _AdapterRegistration(
            metadata=InputMetadata(
                id="rss",
                name="Auto RSS Ingestion [Stage 3B]",
                description="Automated feed collector for arXiv, Hugging Face, and blogs (Deferred to Stage 3B)",
                status="deferred",
                version="0.1.0",
            ),
            module_path="content_creation.inputs.rss",
            class_name="RssInputAdapter",
        )

    def register(
        self,
        adapter_id: str,
        module_path: str,
        class_name: str,
        metadata: InputMetadata,
    ) -> None:
        """Dynamically register an input adapter."""
        self._catalog[adapter_id] = _AdapterRegistration(
            metadata=metadata,
            module_path=module_path,
            class_name=class_name,
        )
        self._instances.pop(adapter_id, None)

    def list_adapters(self) -> List[InputMetadata]:
        """Returns metadata for all input adapters without importing adapter modules."""
        return [entry.metadata for entry in self._catalog.values()]

    def get_adapter_metadata(self, adapter_id: str) -> Optional[InputMetadata]:
        """Returns metadata for a specific adapter, or None if not found."""
        entry = self._catalog.get(adapter_id)
        return entry.metadata if entry else None

    def get_adapter(self, adapter_id: str) -> InputAdapter:
        """Lazy-loads and instantiates the input adapter for adapter_id via importlib.

        Raises:
            KeyError: If adapter_id is not registered.
            ImportError / AttributeError: If adapter module or class cannot be loaded.
        """
        if adapter_id in self._instances:
            return self._instances[adapter_id]

        if adapter_id not in self._catalog:
            raise KeyError(
                f"Input adapter '{adapter_id}' not found in registry. "
                f"Available adapters: {list(self._catalog.keys())}"
            )

        entry = self._catalog[adapter_id]
        logger.info(
            "Lazy-loading input adapter '%s' from %s:%s",
            adapter_id,
            entry.module_path,
            entry.class_name,
        )

        module = importlib.import_module(entry.module_path)
        adapter_cls: Type[InputAdapter] = getattr(module, entry.class_name)
        instance = adapter_cls()
        self._instances[adapter_id] = instance
        return instance

    def is_loaded(self, adapter_id: str) -> bool:
        """Returns True if the adapter has already been instantiated."""
        return adapter_id in self._instances

    def clear(self) -> None:
        """Resets cached instances and resets to default catalog."""
        self._instances.clear()
        self._catalog.clear()
        self._register_default_catalog()


# Global default registry instance and convenience functions
_default_registry = InputAdapterRegistry()


def list_input_adapters() -> List[InputMetadata]:
    """Lists metadata for all registered input adapters."""
    return _default_registry.list_adapters()


def get_adapter_metadata(adapter_id: str) -> Optional[InputMetadata]:
    """Returns metadata for an adapter without loading its class."""
    return _default_registry.get_adapter_metadata(adapter_id)


def get_input_adapter(adapter_id: str) -> InputAdapter:
    """Lazy-loads and returns the InputAdapter instance for adapter_id."""
    return _default_registry.get_adapter(adapter_id)


def is_adapter_loaded(adapter_id: str) -> bool:
    """Checks if an adapter has already been loaded into memory."""
    return _default_registry.is_loaded(adapter_id)


def get_input_registry() -> InputAdapterRegistry:
    """Returns the global InputAdapterRegistry instance."""
    return _default_registry
