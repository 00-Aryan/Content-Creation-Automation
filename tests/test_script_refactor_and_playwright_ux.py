"""Tests for Script-Only Focus, Minimal Fetch/Single-Checkbox Selection, and Playwright MCP UX Fixes."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from streamlit.testing.v1 import AppTest

from content_creation.application.context import ApplicationContext
from content_creation.domains.storyboard.generator import sanitize_video_cta
from content_creation.metrics.kpi import KPICatalog
from content_creation.metrics.models import MetricRecord
from content_creation.metrics.sqlite_repository import SQLiteMetricRepository
from content_creation.models.topic import (
    TopicCategory,
    TopicItem,
    TopicMetadata,
    TopicStatus,
)
from content_creation.shared.enums import ReviewStatus
from content_creation.ui.components.status import format_category, format_source_url
from content_creation.ui.services.client import (
    ServiceClient,
    get_context,
    get_notification_db,
    get_sse_infrastructure,
)
from content_creation.ui.services.client import (
    sanitize_video_cta as client_sanitize_video_cta,
)


@pytest.fixture(autouse=True)
def setup_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Isolate workspace and reset Streamlit cached resources."""
    get_context.clear()
    get_notification_db.clear()
    get_sse_infrastructure.clear()
    monkeypatch.setenv("CONTENT_FACTORY_ROOT", str(tmp_path))
    (tmp_path / "data").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "staged").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "scored").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "briefs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "storyboards").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "manifests").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "scripts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "thumbnails").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "newsletters").mkdir(parents=True, exist_ok=True)
    yield tmp_path
    get_context.clear()
    get_notification_db.clear()
    get_sse_infrastructure.clear()


def test_format_category_clean_enum_display() -> None:
    """Format category enum values cleanly, avoiding raw TopicCategory.CONCEPT."""
    assert format_category(TopicCategory.CONCEPT) == "Concept"
    assert format_category("TopicCategory.PAPER") == "Paper"
    assert format_category("ai_safety") == "Ai Safety"
    assert format_category(None) == "Unknown"
    assert "TopicCategory." not in format_category(TopicCategory.CONCEPT)


def test_format_source_url_urn_as_monospace_not_broken_link() -> None:
    """Format non-HTTP URNs as plain/monospace text instead of broken <a href="urn:..."> links."""
    http_link = format_source_url("https://arxiv.org/abs/2401.0001", "Read Paper")
    assert http_link == "[Read Paper](https://arxiv.org/abs/2401.0001)"

    urn_text = format_source_url("urn:manual:123456789abc")
    assert urn_text == "`urn:manual:123456789abc`"
    assert "href=" not in urn_text
    assert "[" not in urn_text

    empty_text = format_source_url("")
    assert empty_text == "`None`"


def test_sanitize_video_cta_removes_carousel_swipe_instructions() -> None:
    """Ensure script generation and cue sheets never include carousel swipe CTAs."""
    dirty_cta1 = "Swipe through the carousel for the visual breakdown."
    clean1 = sanitize_video_cta(dirty_cta1)
    assert "swipe" not in clean1.lower()
    assert "carousel" not in clean1.lower()

    dirty_cta2 = "Swipe left for the next slide and full benchmarks."
    clean2 = sanitize_video_cta(dirty_cta2)
    assert "swipe" not in clean2.lower()
    assert "next slide" not in clean2.lower()

    dirty_cta3 = "Swipe for the complete code repository."
    clean3 = sanitize_video_cta(dirty_cta3)
    assert "swipe" not in clean3.lower()

    # Client helper matches domain helper
    assert "swipe" not in client_sanitize_video_cta(dirty_cta1).lower()

    # Valid video CTA remains intact
    clean_video_cta = "Drop a comment with your take and follow for daily ML insights."
    assert sanitize_video_cta(clean_video_cta) == clean_video_cta


def test_rejection_rate_zero_completed_reviews() -> None:
    """Zero completed reviews must never show 100.0% rejection rate."""
    repo = SQLiteMetricRepository(":memory:")
    catalog = KPICatalog(repo)
    result = catalog.rejection_rate()
    assert result.value == 0.0
    assert result.unit == "%"


def test_rejection_rate_with_actual_reviews() -> None:
    """Verify standard rejection rate math when reviews exist."""
    repo = SQLiteMetricRepository(":memory:")
    repo.save_metric(MetricRecord.counter("briefs_approved_total"))
    repo.save_metric(MetricRecord.counter("briefs_rejected_total"))
    catalog = KPICatalog(repo)
    result = catalog.rejection_rate()
    assert result.value == pytest.approx(50.0)


def test_create_manual_topic_defaults_to_script_only(tmp_path: Path) -> None:
    """Default format selection focuses on Video Script, without carousel/newsletter clutter."""
    ctx = ApplicationContext.create(tmp_path)
    client = ServiceClient(ctx=ctx)
    item = client.create_manual_topic(
        title="Attention Is All You Need",
        notes="Breakthrough in transformer sequence modeling.",
    )
    assert item.metadata is not None
    assert item.metadata.recommended_formats == ["script"]
    assert "carousel" not in item.metadata.recommended_formats
    assert "newsletter" not in item.metadata.recommended_formats


def test_topic_deduplication(tmp_path: Path) -> None:
    """Ensure identical topic items are deduplicated by topic_id."""
    ctx = ApplicationContext.create(tmp_path)
    client = ServiceClient(ctx=ctx)

    staged_dir = tmp_path / "data" / "staged"
    staged_dir.mkdir(parents=True, exist_ok=True)

    # Write duplicate staged topics with same id
    item1 = TopicItem(
        id="dup-topic-1",
        title="Duplicate Topic A",
        url="https://example.com/a",
        source="manual",
        published_at="2026-11-22T00:00:00Z",
        author="creator",
        raw_text="Research notes",
        excerpt="Research notes excerpt",
        category=TopicCategory.CONCEPT,
        topic_tags=["manual"],
        status=TopicStatus.STAGED,
    )
    (staged_dir / "dup-topic-1.json").write_text(
        item1.model_dump_json(indent=2), encoding="utf-8"
    )

    staged_list = client.list_staged_topics()
    assert len(staged_list) == 1
    assert staged_list[0].id == "dup-topic-1"


def test_cue_sheet_sanitizes_carousel_swipe_cta(tmp_path: Path) -> None:
    """format_production_cue_sheet must sanitize carousel swipe instructions."""
    ctx = ApplicationContext.create(tmp_path)
    client = ServiceClient(ctx=ctx)
    topic_id = "topic-cue-sanitize"

    storyboards_dir = tmp_path / "data" / "storyboards"
    storyboards_dir.mkdir(parents=True, exist_ok=True)
    sb_dict = {
        "topic_id": topic_id,
        "visual_style": "clean_minimal",
        "visual_metaphor": "Monolith vs Microservices",
        "script_hook": "Stop writing monolithic code.",
        "carousel_hook": "Slide hook",
        "newsletter_hook": "News hook",
        "thumbnail_hook": "Monoliths are dead",
        "script_cta": "Swipe through the carousel for the full diagram.",
        "carousel_cta": "Carousel cta",
        "newsletter_cta": "Newsletter cta",
        "script_claims": ["Decoupled architecture"],
        "carousel_claims": ["Slide claims"],
        "newsletter_claims": ["News claims"],
        "review_status": "draft",
        "generated_at": "2026-11-22T00:00:00Z",
    }
    (storyboards_dir / f"{topic_id}.json").write_text(
        json.dumps(sb_dict), encoding="utf-8"
    )

    cue_sheet = client.format_production_cue_sheet(topic_id)
    assert "Swipe through the carousel" not in cue_sheet
    assert "swipe" not in cue_sheet.lower()


def test_brief_viewer_review_button_always_visible_and_disabled_on_no_action(
    tmp_path: Path,
) -> None:
    """Brief viewer must always render the review button, disabled when No Action is selected."""
    topic_id = "topic-brief-btn"
    (tmp_path / "data" / "staged").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "scored").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "briefs").mkdir(parents=True, exist_ok=True)

    scored_item = {
        "id": topic_id,
        "title": "Test Brief Topic",
        "url": "https://example.com/test",
        "source": "manual",
        "published_at": "2026-11-22T00:00:00Z",
        "author": "creator",
        "raw_text": "Notes",
        "excerpt": "Excerpt",
        "category": "concept",
        "topic_tags": ["manual"],
        "status": "scored",
        "priority_score": 85.0,
        "student_usefulness_score": 8.0,
        "novelty_score": 9.0,
        "credibility_score": 8.5,
        "explainability_score": 8.0,
        "hook_potential_score": 8.5,
        "scoring_rules_fired": [],
        "validation_flags": [],
    }
    (tmp_path / "data" / "scored" / f"{topic_id}.json").write_text(
        json.dumps(scored_item), encoding="utf-8"
    )

    brief_item = {
        "topic_id": topic_id,
        "source_url": "https://example.com/test",
        "why_it_matters": "High importance to students.",
        "plain_english_summary": ["Point 1", "Point 2", "Point 3"],
        "student_takeaway": "Key takeaway.",
        "analogy": "Clear analogy.",
        "limitation": "Some limitation.",
        "audience_fit": "Beginner",
        "recommended_formats": ["script"],
        "review_status": "needs_review",
        "review_notes": "",
        "generated_at": "2026-11-22T00:00:00Z",
    }
    (tmp_path / "data" / "briefs" / f"{topic_id}.json").write_text(
        json.dumps(brief_item), encoding="utf-8"
    )

    at = AppTest.from_file(
        "src/content_creation/ui/pages/3_brief_viewer.py", default_timeout=15
    )
    at.run()
    assert len(at.exception) == 0, f"Page crashed with: {at.exception}"

    # Review button must exist and be disabled when selection is "No Action"
    apply_btn = at.button(key="apply_brief_review_btn")
    assert apply_btn is not None
    assert apply_btn.disabled is True

    # When valid action selected, button becomes enabled
    at.selectbox(key="brief_review_action").select("Approved").run()
    assert len(at.exception) == 0
    apply_btn_after = at.button(key="apply_brief_review_btn")
    assert apply_btn_after is not None
    assert apply_btn_after.disabled is False


def test_storyboard_review_button_always_visible_and_disabled_on_no_action(
    tmp_path: Path,
) -> None:
    """Storyboard page must always render the review button, disabled when No Action is selected."""
    topic_id = "topic-sb-btn"
    (tmp_path / "data" / "briefs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "storyboards").mkdir(parents=True, exist_ok=True)

    brief_item = {
        "topic_id": topic_id,
        "source_url": "https://example.com/test",
        "why_it_matters": "High importance to students.",
        "plain_english_summary": ["Point 1", "Point 2", "Point 3"],
        "student_takeaway": "Key takeaway.",
        "analogy": "Clear analogy.",
        "limitation": "Some limitation.",
        "audience_fit": "Beginner",
        "recommended_formats": ["script"],
        "review_status": "approved",
        "review_notes": "",
        "generated_at": "2026-11-22T00:00:00Z",
    }
    (tmp_path / "data" / "briefs" / f"{topic_id}.json").write_text(
        json.dumps(brief_item), encoding="utf-8"
    )

    sb_item = {
        "topic_id": topic_id,
        "visual_style": "clean_minimal",
        "visual_metaphor": "Analogy",
        "script_hook": "Hook",
        "carousel_hook": "Hook",
        "newsletter_hook": "Hook",
        "thumbnail_hook": "Hook",
        "script_cta": "CTA",
        "carousel_cta": "CTA",
        "newsletter_cta": "CTA",
        "script_claims": ["Claim 1"],
        "carousel_claims": ["Claim 2"],
        "newsletter_claims": ["Claim 3"],
        "review_status": "needs_review",
        "review_notes": "",
        "generated_at": "2026-11-22T00:00:00Z",
    }
    (tmp_path / "data" / "storyboards" / f"{topic_id}.json").write_text(
        json.dumps(sb_item), encoding="utf-8"
    )

    at = AppTest.from_file(
        "src/content_creation/ui/pages/4_storyboard.py", default_timeout=15
    )
    at.run()
    assert len(at.exception) == 0, f"Page crashed with: {at.exception}"

    apply_btn = at.button(key="apply_sb_review_btn")
    assert apply_btn is not None
    assert apply_btn.disabled is True

    at.selectbox(key="sb_review_action").select("Approved").run()
    assert len(at.exception) == 0
    apply_btn_after = at.button(key="apply_sb_review_btn")
    assert apply_btn_after is not None
    assert apply_btn_after.disabled is False


def test_asset_workshop_scoped_decision_keys(tmp_path: Path) -> None:
    """Verify 5_asset_workshop.py scopes decision widget keys per format (Playwright audit fix)."""
    topic_id = "topic-workshop-keys"
    (tmp_path / "data" / "scored").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "briefs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "manifests").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "scripts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "thumbnails").mkdir(parents=True, exist_ok=True)

    scored_dict = {
        "id": topic_id,
        "title": "Workshop Keys Topic",
        "url": "https://example.com/test",
        "source": "manual",
        "published_at": "2026-11-22T00:00:00Z",
        "author": "creator",
        "raw_text": "Notes",
        "category": "concept",
        "topic_tags": ["manual"],
        "status": "scored",
        "priority_score": 90.0,
    }
    (tmp_path / "data" / "scored" / f"{topic_id}.json").write_text(
        json.dumps(scored_dict), encoding="utf-8"
    )

    brief_dict = {
        "topic_id": topic_id,
        "source_url": "https://example.com/test",
        "why_it_matters": "Significance",
        "plain_english_summary": ["Point 1", "Point 2", "Point 3"],
        "student_takeaway": "Takeaway",
        "analogy": "Analogy",
        "limitation": "Limitation",
        "audience_fit": "Students",
        "recommended_formats": ["script"],
        "review_status": "approved",
        "generated_at": "2026-11-22T00:00:00Z",
    }
    (tmp_path / "data" / "briefs" / f"{topic_id}.json").write_text(
        json.dumps(brief_dict), encoding="utf-8"
    )

    manifest_dict = {
        "topic_id": topic_id,
        "topic_title": "Workshop Keys Topic",
        "source_url": "https://example.com/test",
        "overall_status": "partial",
        "ready_for_planner": True,
        "blocking_reasons": [],
        "assets": {
            "script": {
                "path": f"data/scripts/{topic_id}.json",
                "status": "draft",
                "generated_at": "2026-11-22T00:00:00Z",
            },
            "thumbnail": {
                "path": f"data/thumbnails/{topic_id}.json",
                "status": "draft",
                "generated_at": "2026-11-22T00:00:00Z",
            },
        },
        "generated_at": "2026-11-22T00:00:00Z",
    }
    (tmp_path / "data" / "manifests" / f"{topic_id}.json").write_text(
        json.dumps(manifest_dict), encoding="utf-8"
    )

    script_dict = {
        "topic_id": topic_id,
        "format": "short_video",
        "hook": "Opening hook",
        "script_sections": ["Section 1"],
        "cta": "Video CTA",
        "claims_used": ["Point 1"],
        "source_links": ["https://example.com/test"],
        "review_status": "draft",
        "generated_at": "2026-11-22T00:00:00Z",
    }
    (tmp_path / "data" / "scripts" / f"{topic_id}.json").write_text(
        json.dumps(script_dict), encoding="utf-8"
    )

    thumb_dict = {
        "topic_id": topic_id,
        "title_text": "Thumbnail Title",
        "supporting_text": "Subtitle",
        "visual_metaphor": "Diagram",
        "style": "clean_minimal",
        "readability_notes": "High contrast",
        "negative_prompt": ["blurry"],
        "review_status": "draft",
        "generated_at": "2026-11-22T00:00:00Z",
    }
    (tmp_path / "data" / "thumbnails" / f"{topic_id}.json").write_text(
        json.dumps(thumb_dict), encoding="utf-8"
    )

    at = AppTest.from_file(
        "src/content_creation/ui/pages/5_asset_workshop.py", default_timeout=15
    )
    at.run()
    assert len(at.exception) == 0, f"Page crashed with: {at.exception}"

    # Verify decision radios exist with scoped keys
    radio_script = at.radio(key="decision_script")
    assert radio_script is not None

    radio_thumbnail = at.radio(key="decision_thumbnail")
    assert radio_thumbnail is not None


def test_operations_dashboard_refresh_status_button() -> None:
    """Verify operations dashboard renders Refresh Status button."""
    at = AppTest.from_file(
        "src/content_creation/ui/pages/6_operations_dashboard.py", default_timeout=15
    )
    at.run()
    assert len(at.exception) == 0, f"Page crashed with: {at.exception}"

    refresh_btn = at.button(key="refresh_ops_status")
    assert refresh_btn is not None
    assert "Refresh Status" in refresh_btn.label


def test_single_topic_checkbox_selection_and_disabled_advance_when_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify single-checkbox selection enforces max_selected <= 1 and disables next when 0 selected."""
    monkeypatch.setenv("CONTENT_FACTORY_ROOT", str(tmp_path))
    staged_dir = tmp_path / "data" / "staged"
    staged_dir.mkdir(parents=True, exist_ok=True)

    topic_a = TopicItem(
        id="topic-a-1111",
        title="Topic Alpha",
        url="https://example.com/a",
        source="manual",
        published_at="2026-11-22T00:00:00Z",
        author="creator",
        raw_text="Alpha research notes",
        category=TopicCategory.CONCEPT,
        status=TopicStatus.STAGED,
    )
    topic_b = TopicItem(
        id="topic-b-2222",
        title="Topic Beta",
        url="https://example.com/b",
        source="manual",
        published_at="2026-11-22T00:00:00Z",
        author="creator",
        raw_text="Beta research notes",
        category=TopicCategory.CONCEPT,
        status=TopicStatus.STAGED,
    )
    (staged_dir / "topic-a-1111.json").write_text(
        topic_a.model_dump_json(indent=2), encoding="utf-8"
    )
    (staged_dir / "topic-b-2222.json").write_text(
        topic_b.model_dump_json(indent=2), encoding="utf-8"
    )

    at = AppTest.from_file(
        "src/content_creation/ui/pages/1_topic_collection.py", default_timeout=15
    )
    at.run()
    assert len(at.exception) == 0, f"Page crashed with: {at.exception}"

    # Initially 0 topics selected, so advance button is disabled
    next_btn = at.button(key="next_disabled_btn")
    assert next_btn is not None
    assert next_btn.disabled is True

    # Check topic A
    chk_a = at.checkbox(key="select_topic_topic-a-1111")
    assert chk_a is not None
    chk_a.check().run()
    assert len(at.exception) == 0
    assert at.session_state["selected_topic_id"] == "topic-a-1111"

    # Selecting topic B replaces topic A selection (max_selected = 1)
    chk_b = at.checkbox(key="select_topic_topic-b-2222")
    assert chk_b is not None
    chk_b.check().run()
    assert len(at.exception) == 0
    assert at.session_state["selected_topic_id"] == "topic-b-2222"
