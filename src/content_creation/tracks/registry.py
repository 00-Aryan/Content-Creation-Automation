"""Lightweight, lazy-loaded track plugin registry.

Resolves track plugins on demand via importlib. Tracks and heavy adapters
are NOT imported into sys.modules until explicitly requested by ID.
"""

from dataclasses import dataclass
import importlib
import logging
from typing import Dict, List, Optional, Type

from content_creation.tracks.base import TrackMetadata, TrackPlugin

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _TrackRegistration:
    metadata: TrackMetadata
    module_path: str
    class_name: str


class TrackRegistry:
    """Registry managing lazy resolution of content track plugins."""

    def __init__(self) -> None:
        self._catalog: Dict[str, _TrackRegistration] = {}
        self._instances: Dict[str, TrackPlugin] = {}
        self._register_default_catalog()

    def _register_default_catalog(self) -> None:
        """Populates default track metadata without importing plugin modules."""
        self._catalog["education"] = _TrackRegistration(
            metadata=TrackMetadata(
                id="education",
                name="Education",
                description="ML/AI educational content for students & engineers",
                status="active",
                version="1.0.0",
                default_mode="manual",
                supported_modes=["manual", "rss"],
                output_formats=["script", "cue_sheet", "viral_reel_json"],
            ),
            module_path="content_creation.tracks.education.plugin",
            class_name="EducationTrackPlugin",
        )
        self._catalog["gaming"] = _TrackRegistration(
            metadata=TrackMetadata(
                id="gaming",
                name="Gaming",
                description="Gaming clips, highlights & breakdown track [Coming Soon]",
                status="coming_soon",
                version="0.1.0",
                default_mode="manual",
                supported_modes=["manual"],
                output_formats=["cue_sheet"],
            ),
            module_path="content_creation.tracks.gaming.plugin",
            class_name="GamingTrackStub",
        )

    def register(
        self,
        track_id: str,
        module_path: str,
        class_name: str,
        metadata: TrackMetadata,
    ) -> None:
        """Register a new track definition dynamically."""
        self._catalog[track_id] = _TrackRegistration(
            metadata=metadata,
            module_path=module_path,
            class_name=class_name,
        )
        # Invalidate cached instance if replacing registration
        self._instances.pop(track_id, None)

    def list_tracks(self) -> List[TrackMetadata]:
        """Returns metadata for all available tracks without loading plugin modules."""
        return [entry.metadata for entry in self._catalog.values()]

    def get_track_metadata(self, track_id: str) -> Optional[TrackMetadata]:
        """Returns metadata for a specific track, or None if not found."""
        entry = self._catalog.get(track_id)
        return entry.metadata if entry else None

    def load_track(self, track_id: str) -> TrackPlugin:
        """Lazy-loads and instantiates the track plugin for track_id via importlib.

        Raises:
            KeyError: If track_id is not registered.
            ImportError / AttributeError: If plugin module or class cannot be loaded.
        """
        if track_id in self._instances:
            return self._instances[track_id]

        if track_id not in self._catalog:
            raise KeyError(
                f"Track '{track_id}' not found in registry. "
                f"Available tracks: {list(self._catalog.keys())}"
            )

        entry = self._catalog[track_id]
        logger.info(
            "Lazy-loading track '%s' from %s:%s",
            track_id,
            entry.module_path,
            entry.class_name,
        )

        module = importlib.import_module(entry.module_path)
        plugin_cls: Type[TrackPlugin] = getattr(module, entry.class_name)
        instance = plugin_cls()
        self._instances[track_id] = instance
        return instance

    def is_loaded(self, track_id: str) -> bool:
        """Returns True if the plugin instance has already been instantiated."""
        return track_id in self._instances

    def clear(self) -> None:
        """Clears cached instances and resets default catalog."""
        self._instances.clear()
        self._catalog.clear()
        self._register_default_catalog()


# Global module-level registry instance and convenience functions
_default_registry = TrackRegistry()


def list_tracks() -> List[TrackMetadata]:
    """Lists metadata for all registered tracks without importing plugin classes."""
    return _default_registry.list_tracks()


def get_track_metadata(track_id: str) -> Optional[TrackMetadata]:
    """Returns metadata for track_id without importing plugin class."""
    return _default_registry.get_track_metadata(track_id)


def load_track(track_id: str) -> TrackPlugin:
    """Lazy-loads and returns the TrackPlugin instance for track_id."""
    return _default_registry.load_track(track_id)


def is_track_loaded(track_id: str) -> bool:
    """Checks if a track has already been loaded into memory."""
    return _default_registry.is_loaded(track_id)


def get_track_registry() -> TrackRegistry:
    """Returns the global TrackRegistry instance."""
    return _default_registry
