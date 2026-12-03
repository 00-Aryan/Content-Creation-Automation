"""Sprint 2 (Phase 6.2): Gaming Numeric/Clip-Cue Guardrails & Shot Sheet Export API Tests."""

from pathlib import Path
from typing import Generator, Tuple
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from content_creation.api.app import create_app
from content_creation.api.dependencies import get_service_client
from content_creation.application.context import ApplicationContext
from content_creation.contracts.agency import (
    DirectorStoryboardContract,
    DirectorVisualCueContract,
    GamingInputsContract,
)
from content_creation.models.topic import ScoredTopicItem, TopicCategory, TopicStatus
from content_creation.tracks.base import ProductionTopic
from content_creation.tracks.education.models import (
    DirectorCueSheet,
    DirectorScene,
    StrategistOutput,
    WriterOutput,
)
from content_creation.tracks.education.plugin import (
    EducationTrackPlugin,
    compute_clip_cue_coverage,
    verify_gaming_numbers,
)
from content_creation.ui.services.client import ServiceClient


@pytest.fixture
def sprint2_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Tuple[TestClient, ServiceClient, ApplicationContext], None, None]:
    """Isolated environment with seeded topic for testing FastAPI script routes."""
    (tmp_path / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("CONTENT_FACTORY_ROOT", str(tmp_path))
    monkeypatch.setenv(
        "CONTENT_FACTORY_DB_PATH", str(tmp_path / "data" / "content_factory.db")
    )
    ctx = ApplicationContext.create(base_dir=tmp_path)

    topic_item = ScoredTopicItem(
        id="gaming_topic_1",
        title="Iso Shield Nerf Breakdown",
        url="https://riotgames.com/valorant/patch-8-11",
        source="manual",
        published_at="2026-11-23T00:00:00Z",
        excerpt="Iso double tap duration reduced from 20s to 12s in patch 8.11.",
        raw_text="Iso double tap duration reduced from 20s to 12s in patch 8.11.",
        category=TopicCategory.PAPER,
        topic_tags=["valorant", "patch_notes"],
        status=TopicStatus.SCORED,
        priority_score=90.0,
    )
    ctx.storage.save_scored(topic_item)

    client = ServiceClient(ctx=ctx)
    app = create_app()
    app.dependency_overrides[get_service_client] = lambda: client

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client, client, ctx


# ==============================================================================
# 1. Unit Tests for Pure Guardrails
# ==============================================================================


def test_verify_gaming_numbers_catches_unverified_units_and_deltas():
    """verify_gaming_numbers extracts units and arrow deltas not present in source."""
    source = "Cooldown reduced from 20s -> 12s. Damage increased by 15% and hp buffed to 150hp."

    # All numbers verified
    cues_verified = [
        DirectorVisualCueContract(
            beat_index=1,
            start_second=0.0,
            end_second=3.0,
            spoken_line="Cooldown went from 20s -> 12s.",
            visual_type="text_overlay",
            visual_description="Split screen comparing 20s and 12s timers.",
            on_screen_text="15% BUFF",
        )
    ]
    unverified = verify_gaming_numbers(
        "He gained 150hp in the fight.", cues_verified, source
    )
    assert unverified == []

    # Unverified unit and delta
    cues_unverified = [
        DirectorVisualCueContract(
            beat_index=1,
            start_second=0.0,
            end_second=3.0,
            spoken_line="Cooldown dropped from 20s -> 8s with 18s total cooldown.",
            visual_type="text_overlay",
            visual_description="Split screen timer comparing timers.",
            on_screen_text="35dmg HEADSHOT",
        )
    ]
    unv = verify_gaming_numbers("He takes 500ms to recover.", cues_unverified, source)
    assert "8s" in unv or "20s -> 8s" in unv
    assert "18s" in unv
    assert "35dmg" in unv
    assert "500ms" in unv


def test_compute_clip_cue_coverage_bounds_and_phrases():
    """compute_clip_cue_coverage returns 1.0 for empty cues and discounts vague phrases or short descriptions."""
    assert compute_clip_cue_coverage([]) == 1.0

    # 4 valid cues, 1 with generic phrase "show gameplay footage"
    cues = [
        DirectorVisualCueContract(
            beat_index=1,
            start_second=0.0,
            end_second=3.0,
            spoken_line="Line 1",
            visual_type="diagram",
            visual_description="Freeze frame zoom punch on crosshair alignment with killfeed flash.",
        ),
        DirectorVisualCueContract(
            beat_index=2,
            start_second=3.0,
            end_second=6.0,
            spoken_line="Line 2",
            visual_type="diagram",
            visual_description="Terminal benchmark comparison visualizing throughput speedup.",
        ),
        DirectorVisualCueContract(
            beat_index=3,
            start_second=6.0,
            end_second=9.0,
            spoken_line="Line 3",
            visual_type="diagram",
            visual_description="Minimap ping highlighting rotation route through haven garage.",
        ),
        DirectorVisualCueContract(
            beat_index=4,
            start_second=9.0,
            end_second=12.0,
            spoken_line="Line 4",
            visual_type="diagram",
            visual_description="Side-by-side recoil spread comparison on 50-meter target.",
        ),
        DirectorVisualCueContract(
            beat_index=5,
            start_second=12.0,
            end_second=15.0,
            spoken_line="Line 5",
            visual_type="diagram",
            visual_description="Show gameplay footage of the clutch play happening live.",
        ),
    ]

    # 4 out of 5 valid = 0.80 (< 0.85)
    coverage = compute_clip_cue_coverage(cues)
    assert coverage == 0.80


# ==============================================================================
# 2. FastAPI Request Validation for Gaming Inputs
# ==============================================================================


def test_generate_script_rejects_missing_gaming_inputs_for_gaming_esports(
    sprint2_env: Tuple[TestClient, ServiceClient, ApplicationContext],
):
    """POST /scripts/generate with plugin_id='gaming_esports' returns 422 if gaming_inputs is omitted."""
    test_client, _, _ = sprint2_env

    resp = test_client.post(
        "/scripts/generate",
        json={"topic_id": "gaming_topic_1", "plugin_id": "gaming_esports"},
    )
    assert resp.status_code == 422
    assert (
        "gaming_inputs is required when plugin_id is 'gaming_esports'"
        in resp.json()["detail"]
    )


def test_generate_script_rejects_invalid_submode_inputs(
    sprint2_env: Tuple[TestClient, ServiceClient, ApplicationContext],
):
    """POST /scripts/generate returns 422 for submode contract validation violations."""
    test_client, _, _ = sprint2_env

    # 1. clutch_breakdown without clip_source_timestamp
    resp1 = test_client.post(
        "/scripts/generate",
        json={
            "topic_id": "gaming_topic_1",
            "plugin_id": "gaming_esports",
            "gaming_inputs": {
                "game_title": "Valorant",
                "submode": "clutch_breakdown",
                "source_material": "TenZ 1v3 site retake on Haven A with Sheriff against full buy.",
            },
        },
    )
    assert resp1.status_code == 422

    # 2. patch_notes without patch_version
    resp2 = test_client.post(
        "/scripts/generate",
        json={
            "topic_id": "gaming_topic_1",
            "plugin_id": "gaming_esports",
            "gaming_inputs": {
                "game_title": "Valorant",
                "submode": "patch_notes",
                "source_material": "Iso shield duration reduced from 20s to 12s.",
            },
        },
    )
    assert resp2.status_code == 422


# ==============================================================================
# 3. Numeric Guardrail & Writer Revision Loop
# ==============================================================================


def test_numeric_guardrail_triggers_writer_retry_and_terminates():
    """Numeric guardrail flags unverified numbers, forces approved=False, and retries up to max_revisions=2."""
    plugin = EducationTrackPlugin()
    topic = ProductionTopic(
        id="topic_val_iso",
        title="Valorant 8.11 Iso Nerf",
        raw_context="Iso double tap duration reduced from 20s to 12s in patch 8.11.",
        track_id="education",
        status="pinned",
    )

    registry_plugin = (
        plugin._dir.parent.parent.parent.parent / "config" / "domain_plugins"
    )
    from content_creation.tracks.education.domain_plugins import DomainPluginRegistry

    reg = DomainPluginRegistry()
    domain_plugin = reg.get("gaming_esports")

    gaming_inputs = GamingInputsContract(
        game_title="Valorant",
        submode="patch_notes",
        patch_version="8.11",
        source_material="Iso double-tap duration reduced from 20s to 12s in patch 8.11.",
        target_rank_tier="ranked_climber",
    )

    # Mock writer to always output unverified "18s cooldown"
    call_count = {"writer": 0}

    def mock_llm_runner(prompt: str, system: str, role: str = "") -> str:
        if role == "writer":
            call_count["writer"] += 1
            return (
                '{"hook_spoken": "Iso just got gutted with an 18s cooldown.", '
                '"body_spoken": "His shield now takes 18s to activate which ruins site entry.", '
                '"call_to_action": "Follow for more patch breakdowns.", '
                '"full_script": "Iso just got gutted with an 18s cooldown. His shield now takes 18s to activate.", '
                '"estimated_duration_sec": 45, "word_count": 80, '
                '"key_takeaway": "Iso shield is unviable for solo site entry."}'
            )
        elif role == "strategist":
            return plugin._generate_fallback_strategist(topic).model_dump_json()
        elif role == "director":
            return (
                '{"opening_visual_hook": "High-contrast visual hook over terminal benchmark comparison", '
                '"cues": [{"beat_index": 1, "start_second": 0.0, "end_second": 4.0, "spoken_line": "Line", '
                '"visual_type": "diagram", "visual_description": "Concrete visual scene description with 15+ characters", '
                '"on_screen_text": "TEXT", "pacing_cue": "normal", "source_clip_ref": "ref1"}], '
                '"total_duration_seconds": 4.0}'
            )
        return "{}"

    res = plugin.execute_chain(
        topic,
        llm_runner=mock_llm_runner,
        domain_plugin=domain_plugin,
        gaming_inputs=gaming_inputs,
        max_revisions=2,
    )

    # Initial pass + 2 revisions = 3 writer calls
    assert call_count["writer"] == 3
    assert res.revision_count == 2
    assert res.critique is not None
    assert res.critique.approved is False
    assert res.critique.numeric_delta_verified is False
    assert "18s" in res.critique.unverified_numbers


# ==============================================================================
# 4. Clip-Cue Guardrail Rejection (< 0.85 Coverage)
# ==============================================================================


def test_clip_cue_guardrail_rejects_generic_beat_sheet():
    """Clip-cue guardrail rejects draft when >15% of cues are generic (clip_cue_coverage < 0.85)."""
    plugin = EducationTrackPlugin()
    topic = ProductionTopic(
        id="topic_clip_cue",
        title="Clutch Analysis",
        raw_context="TenZ 1v3 retake with Sheriff.",
        track_id="education",
        status="pinned",
    )
    from content_creation.tracks.education.domain_plugins import DomainPluginRegistry

    reg = DomainPluginRegistry()
    domain_plugin = reg.get("gaming_esports")

    gaming_inputs = GamingInputsContract(
        game_title="Valorant",
        submode="clutch_breakdown",
        clip_source_timestamp="01:14-01:32",
        source_material="TenZ 1v3 retake with Sheriff on A site.",
        target_rank_tier="ranked_climber",
    )

    def mock_llm_vague_cues(prompt: str, system: str, role: str = "") -> str:
        if role == "writer":
            return (
                '{"hook_spoken": "Watch this insane Sheriff clutch play.", '
                '"body_spoken": "He holds the angle and clicks heads cleanly.", '
                '"call_to_action": "Drop a comment below.", '
                '"full_script": "Watch this insane Sheriff clutch play. He holds the angle.", '
                '"estimated_duration_sec": 35, "word_count": 60, '
                '"key_takeaway": "Sheriff crosshair placement wins 1v3 rounds."}'
            )
        elif role == "strategist":
            return plugin._generate_fallback_strategist(topic).model_dump_json()
        elif role == "director":
            # 2 cues: 1 valid, 1 with generic phrase "gameplay footage" -> 50% coverage (< 85%)
            return (
                '{"opening_visual_hook": "Concrete visual hook opening description 15 chars", '
                '"cues": ['
                '{"beat_index": 1, "start_second": 0.0, "end_second": 3.0, "spoken_line": "Line 1", '
                '"visual_type": "diagram", "visual_description": "Crosshair alignment on the corner with frame freeze.", '
                '"on_screen_text": "HEADSHOT", "pacing_cue": "zoom_punch", "source_clip_ref": "clip1"}, '
                '{"beat_index": 2, "start_second": 3.0, "end_second": 6.0, "spoken_line": "Line 2", '
                '"visual_type": "diagram", "visual_description": "Show gameplay footage of the second duel.", '
                '"on_screen_text": "WIN", "pacing_cue": "normal", "source_clip_ref": "clip2"}'
                "], "
                '"total_duration_seconds": 6.0}'
            )
        return "{}"

    res = plugin.execute_chain(
        topic,
        llm_runner=mock_llm_vague_cues,
        domain_plugin=domain_plugin,
        gaming_inputs=gaming_inputs,
        max_revisions=1,
    )

    assert res.critique is not None
    assert res.critique.clip_cue_coverage == 0.50
    assert res.critique.approved is False
    assert any(
        "Replace generic clip cues" in str(f) for f in res.critique.failing_sections
    )


# ==============================================================================
# 5. Shot Sheet / EDL JSON Export Endpoints
# ==============================================================================


def test_export_script_shot_sheet_and_edl_json(
    sprint2_env: Tuple[TestClient, ServiceClient, ApplicationContext],
):
    """GET /scripts/{topic_id}/export returns 200 with Markdown table or EDL JSON, and 404 for unknown topic."""
    test_client, client, _ = sprint2_env

    # 1. Unknown topic returns 404
    resp_404 = test_client.get(
        "/scripts/nonexistent_topic_999/export?format=shot_sheet_md"
    )
    assert resp_404.status_code == 404
    assert "No generated storyboard found" in resp_404.json()["detail"]

    # 2. Run generation for gaming_topic_1 with valid gaming_inputs
    gen_resp = test_client.post(
        "/scripts/generate",
        json={
            "topic_id": "gaming_topic_1",
            "plugin_id": "gaming_esports",
            "gaming_inputs": {
                "game_title": "Valorant",
                "submode": "patch_notes",
                "patch_version": "8.11",
                "source_material": "Iso double tap duration reduced from 20s to 12s in patch 8.11.",
                "target_rank_tier": "ranked_climber",
            },
        },
    )
    assert gen_resp.status_code == 200
    gen_data = gen_resp.json()
    assert gen_data["storyboard"] is not None

    # 3. Export as shot_sheet_md
    md_resp = test_client.get("/scripts/gaming_topic_1/export?format=shot_sheet_md")
    assert md_resp.status_code == 200
    assert "text/markdown" in md_resp.headers["content-type"]
    md_text = md_resp.text
    # Verify exact required headers
    assert (
        "| Time | Beat | Spoken Line | Clip Cue | Overlay | Pacing | Source Ref |"
        in md_text
    )
    assert "|---|---|---|---|---|---|---|" in md_text

    # 4. Export as edl_json
    json_resp = test_client.get("/scripts/gaming_topic_1/export?format=edl_json")
    assert json_resp.status_code == 200
    assert "application/json" in json_resp.headers["content-type"]
    edl_data = json_resp.json()
    assert edl_data["topic_id"] == "gaming_topic_1"
    assert edl_data["plugin_id"] == "gaming_esports"
    assert "beats" in edl_data
    assert len(edl_data["beats"]) >= 1
    first_beat = edl_data["beats"][0]
    for key in (
        "beat_index",
        "start_second",
        "end_second",
        "spoken_line",
        "visual_type",
        "visual_description",
        "on_screen_text",
        "pacing_cue",
        "source_clip_ref",
    ):
        assert key in first_beat


# ==============================================================================
# 6. Parity: ai_engineering Parity Without gaming_inputs
# ==============================================================================


def test_ai_engineering_generation_continues_working_identically(
    sprint2_env: Tuple[TestClient, ServiceClient, ApplicationContext],
):
    """POST /scripts/generate with ai_engineering and gaming_inputs=None continues working identically."""
    test_client, _, _ = sprint2_env

    resp = test_client.post(
        "/scripts/generate",
        json={"topic_id": "gaming_topic_1", "plugin_id": "ai_engineering"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["plugin_id"] == "ai_engineering"
    assert data["storyboard"] is not None
    assert data["critique"] is not None
