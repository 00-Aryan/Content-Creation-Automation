"""Unit and integration tests for Stages 3-7 LangGraph workflow."""

from pathlib import Path
from typing import Any, Dict

import pytest
from langgraph.types import Command

from content_creation.contracts.score import RubricBreakdown, TopicScoreContract
from content_creation.contracts.topic import TopicItemContract
from content_creation.shared.enums import ReviewStatus, TopicCategory
from content_creation.workflow.graph.builder import build_production_graph
from content_creation.workflow.graph.checkpointer import (
    create_sqlite_saver,
    get_sqlite_checkpointer,
    get_thread_config,
)
from content_creation.workflow.graph.nodes import MAX_REVISIONS
from content_creation.workflow.graph.state import ProductionGraphState


@pytest.fixture
def sample_topic() -> TopicItemContract:
    return TopicItemContract(
        id="test_topic_langgraph",
        title="Decoupled Pipeline Architectures in Production ML",
        url="https://arxiv.org/abs/2611.12345",
        source="arxiv",
        raw_text="A study on decoupling ingestion, scoring, synthesis, and asset generation with typed contracts.",
        category=TopicCategory.PAPER,
        topic_tags=["ml", "architecture", "pipelines"],
    )


@pytest.fixture
def sample_score(sample_topic: TopicItemContract) -> TopicScoreContract:
    return TopicScoreContract(
        topic_id=sample_topic.id,
        composite_score=85.0,
        sub_scores=RubricBreakdown(
            student_usefulness=28.0,
            novelty=22.0,
            credibility=18.0,
            explainability=12.0,
            hook_potential=9.0,
        ),
        decision="scored",
        rules_fired=[
            "student_usefulness",
            "novelty",
            "credibility",
            "explainability",
            "hook_potential",
        ],
    )


def test_thread_config_and_checkpointer_persistence(tmp_path: Path):
    """Verify thread_id config builder and durable SqliteSaver context."""
    db_file = tmp_path / "checkpoints.sqlite"
    cfg = get_thread_config("item_999")
    assert cfg == {"configurable": {"thread_id": "topic_item_999"}}

    with get_sqlite_checkpointer(db_file) as saver:
        graph = build_production_graph(checkpointer=saver)
        assert graph is not None

    assert db_file.exists()


def test_end_to_end_progression_with_sqlite_checkpointer(
    tmp_path: Path,
    sample_topic: TopicItemContract,
    sample_score: TopicScoreContract,
):
    """Test full e2e progression across Stages 3-7 with SQLite checkpointing and approval."""
    db_file = tmp_path / "checkpoints_e2e.sqlite"
    saver = create_sqlite_saver(db_file)
    graph = build_production_graph(checkpointer=saver)
    cfg = get_thread_config(sample_topic.id)

    initial_state: ProductionGraphState = {
        "topic_id": sample_topic.id,
        "topic_item": sample_topic,
        "topic_score": sample_score,
        "revision_count": 0,
        "revision_notes": [],
        "generated_assets": [],
        "review_history": [],
    }

    # Step 1: Run from START to Stage 5 Approval Gate
    output1 = graph.invoke(initial_state, config=cfg)
    assert "__interrupt__" in output1
    interrupts = output1["__interrupt__"]
    assert len(interrupts) == 1
    assert interrupts[0].value.get("gate") == "stage5_approval"

    # Verify Stage 3 & 4 outputs were populated
    snapshot1 = graph.get_state(cfg).values
    assert snapshot1["brief"] is not None
    assert len(snapshot1["brief"].plain_english_summary) == 3
    assert snapshot1["content_intelligence"] is not None
    assert len(snapshot1["content_intelligence"].hooks) >= 4
    assert snapshot1["storyboard"] is not None
    assert "short_video" in snapshot1["storyboard"].formats

    # Step 2: Resume Stage 5 with approval -> runs through Stage 6 Fan-Out -> pauses at Stage 7 Review
    output2 = graph.invoke(Command(resume={"approved": True}), config=cfg)
    assert "__interrupt__" in output2
    interrupts2 = output2["__interrupt__"]
    assert len(interrupts2) == 1
    assert interrupts2[0].value.get("gate") == "stage7_review"

    # Verify Stage 6 generated assets were merged
    snapshot2 = graph.get_state(cfg).values
    generated_assets = snapshot2["generated_assets"]
    assert len(generated_assets) >= 3
    format_types = {a["format_type"] for a in generated_assets}
    assert "short_video" in format_types
    assert "carousel" in format_types
    assert "newsletter" in format_types

    # Step 3: Resume Stage 7 with final approval -> completes graph to Stage 8 prep
    output3 = graph.invoke(Command(resume={"action": "approve"}), config=cfg)
    assert "__interrupt__" not in output3
    assert output3["manifest_ready"] is True
    assert output3["stage7_verdict"] == "approved"
    assert output3["current_stage"] == "complete"

    # Verify immutable ReviewHistoryEntryContract was appended
    assert len(output3["review_history"]) == 1
    review_record = output3["review_history"][0]
    assert review_record["topic_id"] == sample_topic.id
    assert review_record["new_status"] == ReviewStatus.APPROVED


def test_interrupt_pause_and_command_resume_stage5_and_stage7(
    tmp_path: Path,
    sample_topic: TopicItemContract,
    sample_score: TopicScoreContract,
):
    """Test revision loops at Stage 5 and Stage 7 via Command(resume=...)."""
    db_file = tmp_path / "checkpoints_revision.sqlite"
    saver = create_sqlite_saver(db_file)
    graph = build_production_graph(checkpointer=saver)
    cfg = get_thread_config(sample_topic.id)

    initial_state: ProductionGraphState = {
        "topic_id": sample_topic.id,
        "topic_item": sample_topic,
        "topic_score": sample_score,
        "revision_count": 0,
        "revision_notes": [],
        "generated_assets": [],
        "review_history": [],
    }

    # 1. Run to Stage 5
    out1 = graph.invoke(initial_state, config=cfg)
    assert out1["__interrupt__"][0].value.get("gate") == "stage5_approval"

    # 2. Reject at Stage 5 -> loops back to stage5_storyboard and re-interrupts at stage5_approval
    out_rev5 = graph.invoke(
        Command(
            resume={
                "approved": False,
                "instruction": "Target undergraduate students with simpler analogies",
            }
        ),
        config=cfg,
    )
    assert "__interrupt__" in out_rev5
    assert out_rev5["__interrupt__"][0].value.get("gate") == "stage5_approval"

    state_after_rev5 = graph.get_state(cfg).values
    assert any(
        "simpler analogies" in note for note in state_after_rev5["revision_notes"]
    )

    # 3. Approve at Stage 5 -> advances to Stage 7
    out_to_7 = graph.invoke(Command(resume={"approved": True}), config=cfg)
    assert out_to_7["__interrupt__"][0].value.get("gate") == "stage7_review"

    # 4. Request revision at Stage 7 -> loops back to stage5_storyboard and pauses at stage5_approval
    out_rev7 = graph.invoke(
        Command(
            resume={
                "action": "revise",
                "notes": "Newsletter technical breakdown requires more code snippets",
            }
        ),
        config=cfg,
    )
    assert "__interrupt__" in out_rev7
    assert out_rev7["__interrupt__"][0].value.get("gate") == "stage5_approval"

    state_after_rev7 = graph.get_state(cfg).values
    assert state_after_rev7["stage7_verdict"] == "revised"
    assert len(state_after_rev7["review_history"]) == 1
    assert (
        state_after_rev7["review_history"][0]["new_status"] == ReviewStatus.NEEDS_REVIEW
    )

    # 5. Approve Stage 5 and then Stage 7 to reach completion
    graph.invoke(Command(resume={"approved": True}), config=cfg)
    out_final = graph.invoke(Command(resume={"action": "approve"}), config=cfg)

    assert out_final["manifest_ready"] is True
    assert out_final["stage7_verdict"] == "approved"
    assert len(out_final["review_history"]) == 2


def test_parallel_send_asset_generation_multiple_formats(
    tmp_path: Path,
    sample_topic: TopicItemContract,
    sample_score: TopicScoreContract,
):
    """Test parallel Send() fan-out across multiple formats including custom/new formats."""
    db_file = tmp_path / "checkpoints_fanout.sqlite"
    saver = create_sqlite_saver(db_file)
    graph = build_production_graph(checkpointer=saver)
    cfg = get_thread_config(sample_topic.id)

    # Configure 5 diverse formats
    active_formats = ["short_video", "carousel", "newsletter", "thumbnail", "linkedin"]

    initial_state: ProductionGraphState = {
        "topic_id": sample_topic.id,
        "topic_item": sample_topic,
        "topic_score": sample_score,
        "active_formats": active_formats,
        "revision_count": 0,
        "revision_notes": [],
        "generated_assets": [],
        "review_history": [],
    }

    # Reach Stage 5 and approve
    graph.invoke(initial_state, config=cfg)
    out_stage7 = graph.invoke(Command(resume={"approved": True}), config=cfg)

    # Verify all 5 formats were generated and merged in state
    state = graph.get_state(cfg).values
    assets = state["generated_assets"]
    assert len(assets) == 5

    formats_generated = {a["format_type"] for a in assets}
    assert formats_generated == {
        "short_video",
        "carousel",
        "newsletter",
        "thumbnail",
        "linkedin",
    }

    # Verify format-specific payload schemas
    short_video = next(a for a in assets if a["format_type"] == "short_video")
    assert "audio_cues" in short_video
    assert short_video["schema_id"] == "contract:script_payload"

    carousel = next(a for a in assets if a["format_type"] == "carousel")
    assert len(carousel["slides"]) >= 3
    assert carousel["schema_id"] == "contract:carousel_payload"

    newsletter = next(a for a in assets if a["format_type"] == "newsletter")
    assert len(newsletter["sections"]) >= 2
    assert newsletter["schema_id"] == "contract:newsletter_payload"

    thumbnail = next(a for a in assets if a["format_type"] == "thumbnail")
    assert len(thumbnail["color_palette"]) >= 2
    assert thumbnail["schema_id"] == "contract:thumbnail_payload"

    linkedin = next(a for a in assets if a["format_type"] == "linkedin")
    assert len(linkedin["suggested_hashtags"]) >= 2
    assert linkedin["schema_id"] == "contract:linkedin_payload"


def test_critic_retry_cap_no_infinite_loop(
    tmp_path: Path,
    sample_topic: TopicItemContract,
    sample_score: TopicScoreContract,
):
    """Test that the critic bounded retry cap (MAX_REVISIONS = 2) prevents infinite loops."""
    db_file = tmp_path / "checkpoints_critic.sqlite"
    saver = create_sqlite_saver(db_file)
    graph = build_production_graph(checkpointer=saver)
    cfg = get_thread_config(sample_topic.id)

    # Force critic failure on every check
    initial_state: ProductionGraphState = {
        "topic_id": sample_topic.id,
        "topic_item": sample_topic,
        "topic_score": sample_score,
        "operator_instruction": "force_critic_retry: test bounded termination",
        "revision_count": 0,
        "revision_notes": [],
        "generated_assets": [],
        "review_history": [],
    }

    # Should retry up to MAX_REVISIONS and then advance to Stage 5 without looping forever
    output = graph.invoke(initial_state, config=cfg)

    # It must pause at Stage 5 after exhausting retries
    assert "__interrupt__" in output
    assert output["__interrupt__"][0].value.get("gate") == "stage5_approval"

    state = graph.get_state(cfg).values
    assert state["revision_count"] == MAX_REVISIONS
    assert len(state["revision_notes"]) == MAX_REVISIONS
    assert state["brief"] is not None
    assert state["storyboard"] is not None


def test_stage7_revision_clears_stale_assets_on_loopback(
    tmp_path: Path,
    sample_topic: TopicItemContract,
    sample_score: TopicScoreContract,
):
    """Verify that looping back from Stage 7 purges stale assets and does not accumulate duplicates."""
    db_file = tmp_path / "checkpoints_clean_loop.sqlite"
    saver = create_sqlite_saver(db_file)
    graph = build_production_graph(checkpointer=saver)
    cfg = get_thread_config(sample_topic.id)

    # Pass 1: generate 3 formats (short_video, carousel, newsletter)
    initial_state: ProductionGraphState = {
        "topic_id": sample_topic.id,
        "topic_item": sample_topic,
        "topic_score": sample_score,
        "active_formats": ["short_video", "carousel", "newsletter"],
        "revision_count": 0,
        "revision_notes": [],
        "generated_assets": [],
        "review_history": [],
    }

    graph.invoke(initial_state, config=cfg)
    graph.invoke(Command(resume={"approved": True}), config=cfg)

    # Confirm Pass 1 produced 3 assets
    state_pass1 = graph.get_state(cfg).values
    assert len(state_pass1["generated_assets"]) == 3
    assert {a["format_type"] for a in state_pass1["generated_assets"]} == {
        "short_video",
        "carousel",
        "newsletter",
    }

    # Loop back via Stage 7 revise with updated active_formats
    graph.invoke(
        Command(
            resume={
                "action": "revise",
                "notes": "Switch to only thumbnail and linkedin",
                "active_formats": ["thumbnail", "linkedin"],
            }
        ),
        config=cfg,
    )

    # Approve Stage 5 for Pass 2
    graph.invoke(Command(resume={"approved": True}), config=cfg)

    # In Pass 2 at Stage 7, verify generated_assets contains ONLY the 2 new formats (zero stale formats!)
    state_pass2 = graph.get_state(cfg).values
    pass2_formats = {a["format_type"] for a in state_pass2["generated_assets"]}
    assert pass2_formats == {"thumbnail", "linkedin"}
    assert len(state_pass2["generated_assets"]) == 2
