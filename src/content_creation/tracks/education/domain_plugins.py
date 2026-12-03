"""Plug-and-play domain plugin registry and loader for the Education track."""

import logging
import os
from pathlib import Path
from typing import Dict, List, Optional, Union

import yaml

from content_creation.contracts.agency import (
    DomainPluginContract,
    EvaluationWeightsContract,
)

logger = logging.getLogger(__name__)

DEFAULT_PLUGINS_DIR = Path("config") / "domain_plugins"


def _resolve_plugins_dir(custom_path: Optional[Union[Path, str]] = None) -> Path:
    """Resolve the domain plugins directory against repo root or working directory."""
    if custom_path:
        return Path(custom_path)
    repo_root = os.environ.get("CONTENT_FACTORY_ROOT")
    if repo_root:
        cand = Path(repo_root) / "config" / "domain_plugins"
        if cand.exists():
            return cand
    return DEFAULT_PLUGINS_DIR


class DomainPluginRegistry:
    """Registry and loader for modular plug-and-play domain profiles.

    Loads and parses YAML files from config/domain_plugins/ into validated,
    immutable DomainPluginContract instances.
    """

    def __init__(self, plugins_dir: Optional[Union[Path, str]] = None) -> None:
        self._plugins_dir = _resolve_plugins_dir(plugins_dir)
        self._plugins: Dict[str, DomainPluginContract] = {}
        self.reload()

    @property
    def plugins_dir(self) -> Path:
        """Return the active plugins directory path."""
        return self._plugins_dir

    def reload(self) -> None:
        """Scan directory and reload all domain plugin YAML profiles."""
        self._plugins.clear()
        if not self._plugins_dir.exists():
            logger.debug("Domain plugins directory not found at %s", self._plugins_dir)
            return

        yaml_files = sorted(self._plugins_dir.glob("*.yaml"))
        for yaml_file in yaml_files:
            try:
                raw_text = yaml_file.read_text(encoding="utf-8")
                data = yaml.safe_load(raw_text)
                if not isinstance(data, dict):
                    logger.warning("Skipping non-mapping YAML at %s", yaml_file)
                    continue
                plugin = DomainPluginContract(**data)
                self._plugins[plugin.plugin_id] = plugin
            except Exception as ex:
                logger.warning(
                    "Failed to load domain plugin from %s: %s", yaml_file, ex
                )
                raise

    def get(self, plugin_id: str) -> DomainPluginContract:
        """Retrieve a domain plugin contract by plugin_id.

        Args:
            plugin_id: Unique slug of the domain plugin (e.g. 'ai_engineering').

        Returns:
            Immutable DomainPluginContract instance.

        Raises:
            KeyError: If the plugin_id is not registered.
        """
        if plugin_id not in self._plugins:
            available = (
                ", ".join(f"'{p}'" for p in sorted(self._plugins.keys())) or "none"
            )
            raise KeyError(
                f"Domain plugin '{plugin_id}' not found. Available plugins: [{available}]"
            )
        return self._plugins[plugin_id]

    def list_plugins(self) -> List[str]:
        """List all registered domain plugin IDs sorted alphabetically."""
        return sorted(list(self._plugins.keys()))

    def resolve_weights(
        self,
        plugin_id: str,
        override_weights: Optional[EvaluationWeightsContract] = None,
    ) -> EvaluationWeightsContract:
        """Resolve evaluation weights for a plugin, normalizing the result.

        Args:
            plugin_id: Target plugin ID.
            override_weights: Optional custom weights to override domain defaults.

        Returns:
            Normalized EvaluationWeightsContract summing cleanly to 1.0.
        """
        if override_weights is not None:
            return override_weights.normalized()
        plugin = self.get(plugin_id)
        return plugin.default_weights.normalized()
