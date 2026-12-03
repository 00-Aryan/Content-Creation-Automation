"""Tests for pipeline modularity, contracts, format planning, and review immutability."""

import json
import tempfile
from pathlib import Path

import pytest
from pydantic import ValidationError

from content_creation.contracts.base import BaseContract
from content_creation.contracts.review import (
    ReviewDecisionContract,
    ReviewHistoryEntryContract,
)
from content_creation.contracts.score import RubricBreakdown, TopicScoreContract
from content_creation.contracts.storyboard import FormatPlan, StoryboardContract
from content_creation.contracts.topic import TopicItemContract
from content_creation.domains.storyboard import Storyboard
from content_creation.models.topic import ScoredTopicItem, TopicCategory
from content_creation.scoring.config import ScoringConfig
from content_creation.scoring.engine import ScoringEngine
from content_creation.shared.enums import ReviewStatus
from content_creation.storage.local import LocalStorage
from scripts.check_lane_boundaries import check_boundaries

# ==============================================================================
# 1. TopicItemContract Immutability vs. TopicScoreContract Rubric Fields
# ==============================================================================


class TestTopicContractDecoupling:
    """Verifies decoupling of immutable topic items from explicit score contracts."""

    def test_topic_item_contract_immutability(self):
        """TopicItemContract must be frozen and reject in-place mutations or extra fields."""
        topic = TopicItemContract(
            id="topic-abc-123",
            title="Attention Is All You Need",
            url="https://arxiv.org/abs/1706.03762",
            source="arxiv",
            raw_text="The dominant sequence transduction models are based on complex recurrent or convolutional neural networks.",
            category=TopicCategory.PAPER,
            topic_tags=["cs.CL", "ai"],
        )

        assert topic.schema_id == "contract:topic_item"
        assert topic.contract_version == "1.0.0"

        # Mutating frozen contract must raise ValidationError
        with pytest.raises(ValidationError):
            topic.title = "Mutated Title"

        # Injecting extra fields must raise ValidationError (extra="forbid")
        with pytest.raises(ValidationError):
            TopicItemContract(
                id="topic-abc-123",
                title="Attention Is All You Need",
                url="https://arxiv.org/abs/1706.03762",
                source="arxiv",
                raw_text="Sample text",
                extra_scorer_data="forbidden",
            )

    def test_topic_score_contract_typed_rubric_fields(self):
        """TopicScoreContract must hold explicit typed sub-scores and composite score."""
        rubric = RubricBreakdown(
            student_usefulness=92.5,
            novelty=88.0,
            credibility=95.0,
            explainability=84.0,
            hook_potential=90.0,
        )
        score = TopicScoreContract(
            topic_id="topic-abc-123",
            composite_score=89.9,
            sub_scores=rubric,
            rationale="High student usefulness and strong explainability.",
            decision="scored",
            rules_fired=[
                "student_usefulness",
                "novelty",
                "credibility",
                "explainability",
                "hook_potential",
            ],
        )

        assert score.schema_id == "contract:topic_score"
        assert score.topic_id == "topic-abc-123"
        assert score.composite_score == 89.9
        assert score.sub_scores.student_usefulness == 92.5
        assert score.sub_scores.novelty == 88.0
        assert score.sub_scores.credibility == 95.0
        assert score.sub_scores.explainability == 84.0
        assert score.sub_scores.hook_potential == 90.0
        assert "student_usefulness" in score.rules_fired

    def test_scoring_engine_produces_contract_without_mutating_topic(self):
        """ScoringEngine.score_topic produces TopicScoreContract while keeping topic untouched."""
        from content_creation.scoring.config import load_scoring_config

        config = load_scoring_config(Path("config/scoring.yaml"))
        scorer = ScoringEngine(config)

        topic = TopicItemContract(
            id="topic-123",
            title="State-of-the-art Transformers for Multimodal AI Agents",
            url="https://arxiv.org/abs/2401.00000",
            source="arxiv",
            raw_text="In this paper, we introduce a novel breakthrough in transformer architecture.",
            category=TopicCategory.PAPER,
            topic_tags=["cs.AI", "cs.LG"],
        )

        score_contract = scorer.score_topic(topic)

        assert isinstance(score_contract, TopicScoreContract)
        assert score_contract.topic_id == "topic-123"
        assert score_contract.composite_score > 0
        assert score_contract.sub_scores.student_usefulness > 0
        assert score_contract.sub_scores.novelty > 0
        assert score_contract.sub_scores.credibility > 0
        assert score_contract.decision == "scored"
        assert len(score_contract.rules_fired) >= 3

        # Assert topic contract was not modified
        assert topic.title == "State-of-the-art Transformers for Multimodal AI Agents"


# ==============================================================================
# 2. Extensible Format Planning in StoryboardContract (Dict[str, FormatPlan])
# ==============================================================================


class TestStoryboardExtensibleFormatPlanning:
    """Verifies that StoryboardContract and Storyboard support dynamic FormatPlan mappings."""

    def test_storyboard_contract_with_format_plans(self):
        """StoryboardContract maps multiple format types into formats dictionary."""
        plan_video = FormatPlan(
            format_type="short_video",
            hook="Stop scrolling if you train transformers.",
            cta="Subscribe for more deep dives.",
            allocated_claims=["Transformers process tokens in parallel."],
        )
        plan_linkedin = FormatPlan(
            format_type="linkedin",
            hook="Here is what every ML engineer needs to know about attention.",
            cta="Drop your thoughts in the comments.",
            allocated_claims=["Self-attention scales to billions of parameters."],
        )
        plan_gaming = FormatPlan(
            format_type="gaming_clip",
            hook="When the AI bot plays better than you.",
            cta="Follow for more clips.",
            allocated_claims=["Reinforcement learning agent overtakes human speedrun."],
        )

        sb_contract = StoryboardContract(
            topic_id="topic-sb-99",
            formats={
                "short_video": plan_video,
                "linkedin": plan_linkedin,
                "gaming_clip": plan_gaming,
            },
            visual_style="diagram_overlay",
            visual_metaphor="Parallel highway vs. single-lane road",
        )

        assert sb_contract.schema_id == "contract:storyboard"
        assert len(sb_contract.formats) == 3
        assert (
            sb_contract.get_format_plan("short_video").hook
            == "Stop scrolling if you train transformers."
        )
        assert (
            sb_contract.get_format_plan("linkedin").cta
            == "Drop your thoughts in the comments."
        )
        assert sb_contract.get_format_plan("gaming_clip").format_type == "gaming_clip"
        assert (
            "Reinforcement learning agent overtakes human speedrun."
            in sb_contract.get_format_plan("gaming_clip").allocated_claims
        )

    def test_domain_storyboard_conversion_and_extensibility(self):
        """Domain Storyboard converts cleanly to/from StoryboardContract with custom formats."""
        sb = Storyboard(
            topic_id="topic-sb-100",
            generated_at="2026-11-22T00:00:00Z",
            formats_planned=["short_video", "carousel"],
            script_hook="Video Hook",
            carousel_hook="Carousel Hook",
            visual_style="clean_minimal",
            visual_metaphor="Tree branching",
        )

        # Standard formats are automatically populated
        assert "short_video" in sb.formats
        assert sb.formats["short_video"].hook == "Video Hook"

        # Add a custom format without changing Storyboard schema
        sb.add_format_plan(
            FormatPlan(
                format_type="gaming_clip",
                hook="Insane clutch play by autonomous bot",
                cta="Watch full run",
                allocated_claims=["Sub-second reaction latency"],
            )
        )

        assert "gaming_clip" in sb.formats
        assert "gaming_clip" in sb.formats_planned

        # Roundtrip via contract
        contract = sb.to_contract()
        assert isinstance(contract, StoryboardContract)
        assert (
            contract.formats["gaming_clip"].hook
            == "Insane clutch play by autonomous bot"
        )

        restored_sb = Storyboard.from_contract(contract)
        assert restored_sb.topic_id == "topic-sb-100"
        assert restored_sb.get_format_plan("gaming_clip").cta == "Watch full run"


# ==============================================================================
# 3. Immutable Reviewed Artifacts via ReviewHistoryEntryContract
# ==============================================================================


class TestReviewImmutability:
    """Verifies asset artifacts remain immutable on disk when review actions occur."""

    def test_asset_json_remains_immutable_on_review(self):
        """Review transitions must NOT rewrite the asset file; review history must be appended."""
        with tempfile.TemporaryDirectory() as tmpdir:
            storage = LocalStorage(Path(tmpdir))
            topic_id = "topic-immutable-1"

            # Create an asset artifact on disk with initial DRAFT status
            brief_data = {
                "topic_id": topic_id,
                "why_it_matters": "Fundamental breakthroughs in sequence modeling.",
                "plain_english_summary": ["Takeaway 1", "Takeaway 2", "Takeaway 3"],
                "student_takeaway": "Understanding attention mechanisms.",
                "analogy": "Reading all book pages simultaneously.",
                "limitation": "Quadratic memory scaling.",
                "audience_fit": "Computer science undergraduates.",
                "recommended_formats": ["short_video", "carousel"],
                "source_url": "https://example.com/paper",
                "review_status": "draft",
                "generated_at": "2026-11-22T00:00:00Z",
            }
            brief_file = storage.briefs_dir / f"{topic_id}.json"
            brief_file.write_text(json.dumps(brief_data, indent=2))
            initial_content = brief_file.read_text()

            # 1. First review action: APPROVE
            res1 = storage.update_asset_status("brief", topic_id, ReviewStatus.APPROVED)
            assert res1 is True

            # Assert asset file on disk was NOT mutated
            assert brief_file.read_text() == initial_content
            disk_json = json.loads(brief_file.read_text())
            assert disk_json["review_status"] == "draft"

            # Assert review history was recorded in data/review_history/{topic_id}.json
            history_file = storage.review_history_dir / f"{topic_id}.json"
            assert history_file.exists()
            history = storage.get_review_history(topic_id)
            assert len(history) == 1
            assert history[0].asset_type == "brief"
            assert history[0].previous_status == ReviewStatus.DRAFT
            assert history[0].new_status == ReviewStatus.APPROVED

            # Assert effective status resolves dynamically as APPROVED
            assert (
                storage.get_effective_review_status("brief", topic_id)
                == ReviewStatus.APPROVED
            )
            loaded_brief = storage.get_brief(topic_id)
            assert loaded_brief is not None
            assert loaded_brief.review_status == ReviewStatus.APPROVED

            # 2. Second review action: REJECT with reviewer notes
            res2 = storage.update_asset_status_with_notes(
                "brief",
                topic_id,
                ReviewStatus.REJECTED,
                notes="Analogies need simplifying.",
            )
            assert res2 is True

            # Asset file on disk STILL untouched
            assert brief_file.read_text() == initial_content

            # History now has 2 entries (append-only)
            history2 = storage.get_review_history(topic_id)
            assert len(history2) == 2
            assert history2[1].previous_status == ReviewStatus.APPROVED
            assert history2[1].new_status == ReviewStatus.REJECTED
            assert history2[1].notes == "Analogies need simplifying."

            # Effective status resolves to latest entry (REJECTED)
            assert (
                storage.get_effective_review_status("brief", topic_id)
                == ReviewStatus.REJECTED
            )
            assert (
                storage.get_effective_review_notes("brief", topic_id)
                == "Analogies need simplifying."
            )
            loaded_brief2 = storage.get_brief(topic_id)
            assert loaded_brief2.review_status == ReviewStatus.REJECTED
            assert loaded_brief2.review_notes == "Analogies need simplifying."

            # Verify typed contract retrieval
            history_contracts = storage.get_review_history_contracts(topic_id)
            assert len(history_contracts) == 2
            assert isinstance(history_contracts[0], ReviewHistoryEntryContract)
            assert history_contracts[1].new_status == ReviewStatus.REJECTED


# ==============================================================================
# 4. Module & Lane Boundary Verification
# ==============================================================================


class TestLaneBoundaries:
    """Verifies that all codebase lanes adhere to the architectural import matrix."""

    def test_pipeline_lane_boundaries(self):
        """Assert zero forbidden cross-lane imports exist across the codebase."""
        violations = check_boundaries()
        assert (
            violations == []
        ), f"Found architectural boundary violations:\n" + "\n".join(violations)
