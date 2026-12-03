"""Unit tests for tiered model routing, models.yaml configuration, and fallback handling."""

import os
import re
from pathlib import Path

import pytest

from content_creation.inference.models_config import (
    ModelsConfigFile,
    ModelTier,
    estimate_cost_usd,
    get_tier_for_stage,
    load_models_config,
    resolve_model,
)


def test_load_models_config_from_file() -> None:
    """Verify loading and parsing of config/models.yaml."""
    cfg = load_models_config()
    assert isinstance(cfg, ModelsConfigFile)
    assert ModelTier.DEEP_THINKING.value in cfg.tiers
    assert ModelTier.FAST_EXECUTION.value in cfg.tiers

    deep_cfg = cfg.tiers[ModelTier.DEEP_THINKING.value]
    assert deep_cfg.primary_model == "gemini-3.5-flash-lite"
    assert deep_cfg.fallback_model == "gemini-3.1-flash-lite"
    assert deep_cfg.offline_fallback == "mock-deep-thinking"
    assert "strategist" in deep_cfg.allowed_stages
    assert "writer" in deep_cfg.allowed_stages

    fast_cfg = cfg.tiers[ModelTier.FAST_EXECUTION.value]
    assert fast_cfg.primary_model == "gemini-3.1-flash-lite"
    assert fast_cfg.fallback_model == "gemini-3.5-flash-lite"
    assert fast_cfg.offline_fallback == "mock-fast-execution"
    assert "query_expansion" in fast_cfg.allowed_stages


def test_models_yaml_is_single_source_of_model_names() -> None:
    """Python source must read model names from config/models.yaml."""
    source_root = Path(__file__).resolve().parents[1] / "src"
    offenders = [
        str(path)
        for path in source_root.rglob("*.py")
        if re.search(
            r"gemini-\d|meta-llama/|anthropic/claude", path.read_text(encoding="utf-8")
        )
    ]
    assert offenders == []


def test_missing_models_config_fails_clearly(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Could not load model configuration"):
        load_models_config(tmp_path / "missing.yaml")


def test_get_tier_for_stage() -> None:
    """Verify stage to tier mapping."""
    assert get_tier_for_stage("strategist") == ModelTier.DEEP_THINKING
    assert get_tier_for_stage("writer") == ModelTier.DEEP_THINKING
    assert get_tier_for_stage("critic") == ModelTier.DEEP_THINKING
    assert get_tier_for_stage("synthesis") == ModelTier.DEEP_THINKING
    assert get_tier_for_stage("query_expansion") == ModelTier.FAST_EXECUTION
    assert get_tier_for_stage("director") == ModelTier.FAST_EXECUTION
    assert get_tier_for_stage("schema_repair") == ModelTier.FAST_EXECUTION


def test_resolve_model_explicit_override() -> None:
    """Verify explicit override argument takes top precedence."""
    model = resolve_model(
        tier=ModelTier.DEEP_THINKING,
        override_model="custom/my-model:latest",
    )
    assert model == "custom/my-model:latest"


def test_resolve_model_global_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify global environment override is honored."""
    monkeypatch.setenv("CONTENT_CREATION_MODEL_OVERRIDE", "global-test-model")
    model = resolve_model(tier=ModelTier.DEEP_THINKING)
    assert model == "global-test-model"


def test_resolve_model_stage_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify stage-specific environment override takes precedence over tier defaults."""
    monkeypatch.delenv("CONTENT_CREATION_MODEL_OVERRIDE", raising=False)
    monkeypatch.setenv(
        "CONTENT_CREATION_STRATEGIST_MODEL", "specialized-strategist-model"
    )
    model = resolve_model(tier=ModelTier.DEEP_THINKING, stage="strategist")
    assert model == "specialized-strategist-model"


def test_resolve_model_tier_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify tier-specific environment override."""
    monkeypatch.delenv("CONTENT_CREATION_MODEL_OVERRIDE", raising=False)
    monkeypatch.setenv("CONTENT_CREATION_FAST_EXECUTION_MODEL", "fast-override-model")
    model = resolve_model(tier=ModelTier.FAST_EXECUTION)
    assert model == "fast-override-model"


def test_resolve_model_offline_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify fallback to offline mock model when API keys are absent."""
    monkeypatch.delenv("CONTENT_CREATION_MODEL_OVERRIDE", raising=False)
    monkeypatch.delenv("CONTENT_CREATION_DEEP_THINKING_MODEL", raising=False)
    monkeypatch.delenv("CONTENT_CREATION_FAST_EXECUTION_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    deep_model = resolve_model(tier=ModelTier.DEEP_THINKING)
    fast_model = resolve_model(tier=ModelTier.FAST_EXECUTION)

    assert deep_model == "mock-deep-thinking"
    assert fast_model == "mock-fast-execution"


def test_resolve_model_require_live_key() -> None:
    """Verify require_live_key returns primary model even in offline test runner."""
    model = resolve_model(tier=ModelTier.DEEP_THINKING, require_live_key=True)
    assert model == "gemini-3.5-flash-lite"


def test_estimate_cost_usd() -> None:
    """Verify cost calculation across tiers."""
    cost_deep = estimate_cost_usd(
        model="gemini-3.5-flash-lite",
        prompt_tokens=1000,
        completion_tokens=1000,
    )
    # 0.00125 + 0.005 = 0.00625
    assert abs(cost_deep - 0.00625) < 1e-5

    cost_fast = estimate_cost_usd(
        model="gemini-3.1-flash-lite",
        prompt_tokens=1000,
        completion_tokens=1000,
    )
    # 0.0001 + 0.0004 = 0.0005
    assert abs(cost_fast - 0.0005) < 1e-5
