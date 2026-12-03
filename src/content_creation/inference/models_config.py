"""Tiered model router and configuration loader for Content Creation Automation."""

import logging
import os
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import yaml  # type: ignore[import-untyped]
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path("config") / "models.yaml"


class ModelTier(str, Enum):
    """Model execution tiers for synthesis and pipeline stages."""

    DEEP_THINKING = "deep_thinking"
    FAST_EXECUTION = "fast_execution"


class TierConfig(BaseModel):
    """Configuration schema for a specific model tier."""

    description: str = ""
    primary_model: str
    fallback_model: Optional[str] = None
    offline_fallback: str = "mock-model"
    context_window: int = 1048576
    max_output_tokens: int = 4096
    temperature: float = 0.7
    cost_per_1k_prompt_usd: float = 0.001
    cost_per_1k_completion_usd: float = 0.002
    allowed_stages: List[str] = Field(default_factory=list)


class ModelsConfigFile(BaseModel):
    """Complete models.yaml configuration file schema."""

    version: str = "1.0"
    tiers: Dict[str, TierConfig]
    defaults: Dict[str, Any] = Field(default_factory=dict)


def _get_built_in_default_config() -> ModelsConfigFile:
    """Fallback in-memory configuration if config/models.yaml is absent."""
    return ModelsConfigFile(
        version="1.0",
        tiers={
            ModelTier.DEEP_THINKING.value: TierConfig(
                description="Built-in deep thinking tier",
                primary_model="gemini-2.5-pro",
                fallback_model="openrouter/anthropic/claude-3.5-sonnet",
                offline_fallback="mock-deep-thinking",
                context_window=1048576,
                max_output_tokens=8192,
                temperature=0.7,
                cost_per_1k_prompt_usd=0.00125,
                cost_per_1k_completion_usd=0.005,
                allowed_stages=["strategist", "writer", "critic", "synthesis"],
            ),
            ModelTier.FAST_EXECUTION.value: TierConfig(
                description="Built-in fast execution tier",
                primary_model="gemini-2.5-flash",
                fallback_model="openrouter/meta-llama/llama-3.3-70b-instruct",
                offline_fallback="mock-fast-execution",
                context_window=1048576,
                max_output_tokens=4096,
                temperature=0.2,
                cost_per_1k_prompt_usd=0.0001,
                cost_per_1k_completion_usd=0.0004,
                allowed_stages=[
                    "query_expansion",
                    "research_extraction",
                    "schema_repair",
                    "formatting",
                    "director",
                ],
            ),
        },
        defaults={
            "default_tier": "fast_execution",
            "enable_offline_mock_fallback": True,
        },
    )


def load_models_config(
    config_path: Optional[Union[Path, str]] = None,
) -> ModelsConfigFile:
    """Load tiered models configuration from YAML file with fallback to built-ins.

    Args:
        config_path: Optional explicit path to models.yaml.

    Returns:
        Validated ModelsConfigFile instance.
    """
    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    if not path.is_absolute():
        # Check relative to cwd or repo root if available
        repo_root = os.environ.get("CONTENT_FACTORY_ROOT")
        if repo_root:
            cand = Path(repo_root) / path
            if cand.exists():
                path = cand

    if not path.exists():
        logger.warning(
            "Models config file not found at %s. Using default configuration.", path
        )
        return _get_built_in_default_config()

    try:
        content = path.read_text(encoding="utf-8")
        raw_data = yaml.safe_load(content) or {}
        return ModelsConfigFile(**raw_data)
    except Exception as ex:
        logger.error(
            "Failed to parse models config from %s: %s. Using default configuration.",
            path,
            ex,
        )
        return _get_built_in_default_config()


def get_tier_for_stage(stage: str) -> ModelTier:
    """Map synthesis or pipeline stage name to the recommended ModelTier."""
    clean = stage.strip().lower()
    if clean in {"strategist", "writer", "critic", "synthesis", "final_review"}:
        return ModelTier.DEEP_THINKING
    return ModelTier.FAST_EXECUTION


def resolve_model(
    tier: Union[ModelTier, str],
    stage: Optional[str] = None,
    override_model: Optional[str] = None,
    require_live_key: bool = False,
    config: Optional[ModelsConfigFile] = None,
) -> str:
    """Resolve the active model string based on tier, stage, environment, and credentials.

    Precedence:
    1. Explicit `override_model` argument.
    2. Global `CONTENT_CREATION_MODEL_OVERRIDE` environment variable.
    3. Stage-specific override `CONTENT_CREATION_{STAGE}_MODEL`.
    4. Tier-specific override `CONTENT_CREATION_{TIER}_MODEL`.
    5. Primary model from models.yaml (or offline_fallback if no API key is available).

    Args:
        tier: Target ModelTier or string name.
        stage: Optional stage name (e.g. 'strategist', 'query_expansion').
        override_model: Direct model override.
        require_live_key: If True, returns primary_model even if keys are absent.
        config: Optional pre-loaded ModelsConfigFile.

    Returns:
        Exact model string (e.g. 'gemini-2.5-pro', 'mock-deep-thinking').
    """
    if override_model and override_model.strip():
        return override_model.strip()

    global_override = os.environ.get("CONTENT_CREATION_MODEL_OVERRIDE")
    if global_override and global_override.strip():
        return global_override.strip()

    if stage:
        clean_stage = stage.strip().upper().replace("-", "_")
        stage_override = os.environ.get(f"CONTENT_CREATION_{clean_stage}_MODEL")
        if stage_override and stage_override.strip():
            return stage_override.strip()

    tier_key = tier.value if isinstance(tier, ModelTier) else str(tier).lower().strip()
    tier_env_key = f"CONTENT_CREATION_{tier_key.upper()}_MODEL"
    tier_override = os.environ.get(tier_env_key)
    if tier_override and tier_override.strip():
        return tier_override.strip()

    cfg = config or load_models_config()
    tier_cfg = cfg.tiers.get(tier_key)
    if not tier_cfg:
        logger.warning(
            "Tier '%s' not found in configuration. Defaulting to fast_execution.",
            tier_key,
        )
        tier_cfg = cfg.tiers.get(
            ModelTier.FAST_EXECUTION.value,
            _get_built_in_default_config().tiers["fast_execution"],
        )

    if require_live_key:
        return tier_cfg.primary_model

    # Check if any live API key is present
    from content_creation.inference.credentials import resolve_credential

    has_gemini = bool(resolve_credential("GEMINI_API_KEY"))
    has_openrouter = bool(resolve_credential("OPENROUTER_API_KEY"))

    if not (has_gemini or has_openrouter):
        return tier_cfg.offline_fallback

    return tier_cfg.primary_model


def estimate_cost_usd(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    config: Optional[ModelsConfigFile] = None,
) -> float:
    """Calculate estimated cost in USD based on model tier pricing."""
    cfg = config or load_models_config()

    # Search tiers for matching model
    tier_match: Optional[TierConfig] = None
    for tier_cfg in cfg.tiers.values():
        if model in {
            tier_cfg.primary_model,
            tier_cfg.fallback_model,
            tier_cfg.offline_fallback,
        }:
            tier_match = tier_cfg
            break

    if not tier_match:
        # Default to fast_execution tier pricing
        tier_match = cfg.tiers.get(
            ModelTier.FAST_EXECUTION.value,
            _get_built_in_default_config().tiers["fast_execution"],
        )

    prompt_cost = (prompt_tokens / 1000.0) * tier_match.cost_per_1k_prompt_usd
    completion_cost = (
        completion_tokens / 1000.0
    ) * tier_match.cost_per_1k_completion_usd
    return round(prompt_cost + completion_cost, 6)
