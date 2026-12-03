"""High-signal QA test suite for Phase 3A Lazy-Loaded Track Engine & Convergent Creative Chain.

Covers:
- Boundary Value Analysis (BVA): WriterOutput duration/word counts, DirectorCueSheet hook/scenes, ManualInputAdapter.
- State Transition & Gate Isolation: ProductionTopic lifecycle, idempotent pin/unpin, display_label UUID masking.
- Negative & Corrupt Input: LLM JSON markdown fence extraction, schema corruption, malformed URLs/YAML.
- Fault Injection & Concurrency: Corrupt queue JSON recovery, atomic write safety, multi-threaded access (RISK-007).
- Stage Contract Integration: Viral Reel Studio build_reel.py drop-in contract, lazy import isolation (ERR-034).
- Out-of-Scope Upstream Defects: ContentIntelligenceService leaked loop variable priority sorting (ERR-038, xfail).
"""

import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError

import content_creation.inputs.registry as input_reg
import content_creation.tracks.registry as track_reg
from content_creation.inputs.base import InputMetadata
from content_creation.tracks.base import (
    ProductionTopic,
    TopicQueueStatus,
    TrackMetadata,
)
from content_creation.tracks.education.models import (
    DirectorCueSheet,
    DirectorScene,
    StrategistOutput,
    ThreeStepHook,
    WriterOutput,
    export_to_viral_reel_studio,
)
from content_creation.tracks.education.plugin import EducationTrackPlugin
from content_creation.tracks.queue import ProductionQueueManager

# ============================================================================
# 1. Boundary Value Analysis (BVA) & Schema Invariants
# ============================================================================


class TestPhase3ABoundaryValueAnalysis:
    """Covers Boundary Value Analysis for WriterOutput, DirectorCueSheet, and ManualInputAdapter."""

    @pytest.mark.parametrize(
        "duration,is_valid",
        [
            (-1, False),
            (0, False),
            (24, False),
            (25, True),
            (35, True),
            (45, True),
            (55, True),
            (75, True),
            (76, False),
            (100, False),
        ],
    )
    def test_writer_output_duration_boundaries(
        self, duration: int, is_valid: bool
    ) -> None:
        """Covers BVA on WriterOutput estimated_duration_sec bounds (target: 35-55s, allowed: 25-75s)."""
        valid_kwargs = {
            "hook_spoken": "Opening hook line.",
            "body_spoken": "Core body explanation.",
            "call_to_action": "Drop a comment with CODE.",
            "estimated_duration_sec": duration,
            "full_script": "Complete spoken script text.",
            "word_count": 80,
            "key_takeaway": "Understand the core intuition.",
        }
        if is_valid:
            output = WriterOutput(**valid_kwargs)
            assert output.estimated_duration_sec == duration
        else:
            with pytest.raises(ValidationError):
                WriterOutput(**valid_kwargs)

    @pytest.mark.parametrize("word_count", [0, 50, 100, 500])
    def test_writer_output_word_count_boundaries(self, word_count: int) -> None:
        """Covers BVA on WriterOutput word_count values."""
        output = WriterOutput(
            hook_spoken="Hook line.",
            body_spoken="Body line.",
            call_to_action="Comment below.",
            estimated_duration_sec=40,
            full_script="Hook line. Body line. Comment below.",
            word_count=word_count,
            key_takeaway="Key takeaway.",
        )
        assert output.word_count == word_count

    def test_director_cue_sheet_scene_count_boundaries(self) -> None:
        """Covers BVA on DirectorCueSheet scene list length (min_length=1)."""
        # Empty scene list MUST raise ValidationError
        with pytest.raises(ValidationError):
            DirectorCueSheet(
                visual_hook_overlay="STOP SCROLLING",
                scenes=[],
                target_duration_sec=45,
            )

        # 1 scene is valid boundary
        cue_sheet = DirectorCueSheet(
            visual_hook_overlay="STOP SCROLLING",
            scenes=[
                DirectorScene(
                    scene_number=1,
                    visual_cue="Visual angle",
                    spoken_line="Spoken line",
                    sfx_cue="SFX",
                    vocal_energy="Punchy",
                )
            ],
            target_duration_sec=45,
        )
        assert len(cue_sheet.scenes) == 1

    @pytest.mark.parametrize(
        "scene_number,is_valid",
        [
            (-2, False),
            (-1, False),
            (0, False),
            (1, True),
            (5, True),
        ],
    )
    def test_director_scene_number_boundaries(
        self, scene_number: int, is_valid: bool
    ) -> None:
        """Covers BVA on DirectorScene scene_number (ge=1)."""
        valid_kwargs = {
            "scene_number": scene_number,
            "visual_cue": "Camera zoom",
            "spoken_line": "Spoken sentence",
            "sfx_cue": "Chime",
            "vocal_energy": "Calm",
        }
        if is_valid:
            scene = DirectorScene(**valid_kwargs)
            assert scene.scene_number == scene_number
        else:
            with pytest.raises(ValidationError):
                DirectorScene(**valid_kwargs)

    @pytest.mark.parametrize(
        "hook_input,expected_output",
        [
            ("   TWO WORDS   ", "TWO WORDS"),
            ("FLASH ATTENTION SPEEDUP SECRETS", "FLASH ATTENTION SPEEDUP SECRETS"),
            ("  ONE  ", "ONE"),
            (
                "ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE",
                "ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE",
            ),
        ],
    )
    def test_director_visual_hook_overlay_whitespace_and_length(
        self, hook_input: str, expected_output: str
    ) -> None:
        """Covers DirectorCueSheet visual_hook_overlay whitespace stripping and variance tolerance."""
        cue = DirectorCueSheet(
            visual_hook_overlay=hook_input,
            scenes=[
                DirectorScene(
                    scene_number=1,
                    visual_cue="Visual",
                    spoken_line="Spoken",
                    sfx_cue="SFX",
                    vocal_energy="Calm",
                )
            ],
            target_duration_sec=45,
        )
        assert cue.visual_hook_overlay == expected_output

    @pytest.mark.parametrize(
        "title,expect_error",
        [
            ("", True),
            ("   ", True),
            ("\t\n", True),
            ("A", False),
            ("Attention Is All You Need", False),
        ],
    )
    def test_manual_input_adapter_title_boundaries(
        self, title: str, expect_error: bool
    ) -> None:
        """Covers BVA on ManualInputAdapter title validation."""
        from content_creation.inputs.manual import ManualInputAdapter

        adapter = ManualInputAdapter()
        if expect_error:
            with pytest.raises(ValueError, match="title cannot be empty"):
                adapter.normalize_to_topic(
                    title=title, raw_context="Valid context notes"
                )
        else:
            topic = adapter.normalize_to_topic(
                title=title, raw_context="Valid context notes"
            )
            assert topic.title == title.strip()

    @pytest.mark.parametrize(
        "context,expect_error",
        [
            ("", True),
            ("   ", True),
            ("\r\n\t", True),
            ("C", False),
            ("Paper context and notes on rotary embeddings.", False),
        ],
    )
    def test_manual_input_adapter_context_boundaries(
        self, context: str, expect_error: bool
    ) -> None:
        """Covers BVA on ManualInputAdapter raw context validation."""
        from content_creation.inputs.manual import ManualInputAdapter

        adapter = ManualInputAdapter()
        if expect_error:
            with pytest.raises(ValueError, match="context/notes cannot be empty"):
                adapter.normalize_to_topic(title="Valid Title", raw_context=context)
        else:
            topic = adapter.normalize_to_topic(title="Valid Title", raw_context=context)
            assert topic.raw_context == context.strip()

    def test_manual_input_adapter_oversized_context(self) -> None:
        """Covers oversized raw context handling (50,000+ characters) in ManualInputAdapter."""
        from content_creation.inputs.manual import ManualInputAdapter

        adapter = ManualInputAdapter()
        oversized = "Technical benchmark note. " * 2000  # ~52,000 characters
        topic = adapter.normalize_to_topic(
            title="Big Context Paper", raw_context=oversized
        )
        assert len(topic.raw_context) == len(oversized.strip())
        assert topic.title == "Big Context Paper"

    def test_writer_output_carousel_cta_guard(self) -> None:
        """Covers WriterOutput validate_cta_format sanitizing forbidden carousel copy."""
        output = WriterOutput(
            hook_spoken="Hook line.",
            body_spoken="Body line.",
            call_to_action="Swipe left for the next slide.",
            estimated_duration_sec=40,
            full_script="Full script.",
            word_count=50,
            key_takeaway="Takeaway.",
        )
        assert "Swipe left" not in output.call_to_action
        assert output.call_to_action == "Save this video for later."

    def test_manual_input_adapter_pinned_kwarg(self) -> None:
        """Covers ManualInputAdapter pinned=True parameter yielding pinned ProductionTopic."""
        from content_creation.inputs.manual import ManualInputAdapter

        adapter = ManualInputAdapter()
        topic = adapter.normalize_to_topic(
            title="Directly Pinned Topic",
            raw_context="Context",
            pinned=True,
        )
        assert topic.is_pinned
        assert topic.status == "pinned"


# ============================================================================
# 2. State Transitions & Gate Isolation
# ============================================================================


class TestPhase3AStateTransitionsAndGates:
    """Covers ProductionTopic lifecycle, idempotent pin/unpin, and creative chain gate enforcement."""

    def test_production_topic_default_lifecycle_state(self) -> None:
        """Verifies default initialization state of ProductionTopic."""
        topic = ProductionTopic(title="Self-Attention", raw_context="Transformer notes")
        assert topic.status == "draft"
        assert not topic.is_pinned
        assert topic.pinned_at is None
        assert topic.track_id == "education"
        assert topic.source_type == "manual"
        assert isinstance(topic.created_at, datetime)

    def test_production_topic_pin_unpin_transitions_and_idempotency(self) -> None:
        """Verifies pin() and unpin() transitions, timestamps, and idempotency."""
        topic = ProductionTopic(title="MoE Routing", raw_context="Expert routing")

        # 1. First pin transition
        topic.pin()
        assert topic.is_pinned
        assert topic.status == "pinned"
        first_pinned_at = topic.pinned_at
        assert first_pinned_at is not None

        # 2. Idempotent pin call
        topic.pin()
        assert topic.is_pinned
        assert topic.status == "pinned"
        assert topic.pinned_at is not None

        # 3. Unpin transition
        topic.unpin()
        assert not topic.is_pinned
        assert topic.status == "draft"
        assert topic.pinned_at is None

        # 4. Idempotent unpin call
        topic.unpin()
        assert not topic.is_pinned
        assert topic.status == "draft"
        assert topic.pinned_at is None

    @pytest.mark.parametrize(
        "status", ["draft", "pinned", "in_progress", "completed", "rejected"]
    )
    def test_production_topic_custom_lifecycle_statuses(
        self, status: TopicQueueStatus
    ) -> None:
        """Verifies all valid TopicQueueStatus literals are accepted."""
        topic = ProductionTopic(
            title="Topic Status Test", raw_context="Context", status=status
        )
        assert topic.status == status

    def test_production_topic_invalid_status_rejected(self) -> None:
        """Verifies unsupported status literals raise ValidationError."""
        with pytest.raises(ValidationError):
            ProductionTopic(title="Invalid Status Test", raw_context="Context", status="archived")  # type: ignore[arg-type]

    @pytest.mark.parametrize(
        "unpinned_status", ["draft", "in_progress", "completed", "rejected"]
    )
    def test_creative_chain_strictly_rejects_unpinned_topics(
        self, unpinned_status: TopicQueueStatus
    ) -> None:
        """Covers Item 2 Gate: EducationTrackPlugin strictly rejects unpinned topics before chain execution."""
        plugin = EducationTrackPlugin()
        topic = ProductionTopic(
            title="Unpinned Gate Topic",
            raw_context="Should never execute LLM",
            status=unpinned_status,
        )
        assert not topic.is_pinned

        with pytest.raises(ValueError, match="must be in PINNED status"):
            plugin.execute_chain(topic)

    def test_creative_chain_executes_pinned_topic(self) -> None:
        """Verifies that an explicitly pinned topic passes the gate and executes the chain."""
        plugin = EducationTrackPlugin()
        topic = ProductionTopic(
            title="Linear Attention Kernels",
            raw_context="CUDA kernels for sub-quadratic attention calculation.",
            status="pinned",
        )
        assert topic.is_pinned

        strategist, writer, director = plugin.execute_chain(topic)
        assert isinstance(strategist, StrategistOutput)
        assert isinstance(writer, WriterOutput)
        assert isinstance(director, DirectorCueSheet)

    @pytest.mark.parametrize(
        "track_id,title,dt,expected_label",
        [
            (
                "education",
                "Diffusion Models",
                datetime(2026, 11, 22, 10, 0, 0, tzinfo=timezone.utc),
                "[Education] Diffusion Models (2026-11-22)",
            ),
            (
                "gaming",
                "Elden Ring Boss Run",
                datetime(2026, 12, 1, 15, 30, 0, tzinfo=timezone.utc),
                "[Gaming] Elden Ring Boss Run (2026-12-01)",
            ),
            (
                "finance",
                "Options Greeks Explained",
                datetime(2025, 5, 10, tzinfo=timezone.utc),
                "[Finance] Options Greeks Explained (2025-05-10)",
            ),
        ],
    )
    def test_production_topic_display_label_isolation(
        self, track_id: str, title: str, dt: datetime, expected_label: str
    ) -> None:
        """Verifies human-readable [Track] Title (Date) display string formatting."""
        topic = ProductionTopic(
            track_id=track_id, title=title, raw_context="Context", created_at=dt
        )
        assert topic.display_label == expected_label

    def test_production_topic_display_label_strictly_masks_uuid(self) -> None:
        """Verifies internal UUID is strictly excluded from display_label."""
        topic = ProductionTopic(title="DeepSeek R1", raw_context="Context")
        assert topic.id not in topic.display_label
        assert topic.display_label.startswith("[Education] DeepSeek R1")


# ============================================================================
# 3. Negative & Corrupt Input Resilience
# ============================================================================


class TestPhase3ANegativeAndCorruptInputResilience:
    """Covers resilience against corrupt LLM JSON, malformed configs, and invalid input parameters."""

    @pytest.mark.parametrize(
        "raw_input,expected_dict",
        [
            ('```json\n{"pain_point": "Latency"}\n```', {"pain_point": "Latency"}),
            ('```\n{"pain_point": "Latency"}\n```', {"pain_point": "Latency"}),
            ('  {"pain_point": "Latency"}  ', {"pain_point": "Latency"}),
            ('```json\n{"key": "value"}\n```\n', {"key": "value"}),
        ],
    )
    def test_extract_json_markdown_fences_and_clean_json(
        self, raw_input: str, expected_dict: Dict[str, Any]
    ) -> None:
        """Covers EducationTrackPlugin._extract_json handling of markdown code fences."""
        plugin = EducationTrackPlugin()
        extracted = plugin._extract_json(raw_input)
        assert extracted == expected_dict

    @pytest.mark.parametrize(
        "non_dict_json",
        [
            "[1, 2, 3]",
            '"just a string"',
            "12345",
            "true",
        ],
    )
    def test_extract_json_non_dict_fallback(self, non_dict_json: str) -> None:
        """Covers EducationTrackPlugin._extract_json returning empty dict for valid non-dict JSON."""
        plugin = EducationTrackPlugin()
        extracted = plugin._extract_json(non_dict_json)
        assert extracted == {}

    def test_extract_json_corrupt_json_raises(self) -> None:
        """Covers EducationTrackPlugin._extract_json raising JSONDecodeError on truncated/malformed JSON."""
        plugin = EducationTrackPlugin()
        with pytest.raises(json.JSONDecodeError):
            plugin._extract_json('{"unclosed_key": "val')

    def test_creative_chain_llm_runner_corrupt_json_fails(self) -> None:
        """Verifies that an injected LLM runner returning corrupt JSON raises JSONDecodeError."""
        plugin = EducationTrackPlugin()
        topic = ProductionTopic(
            title="Kernel Fusion", raw_context="Notes", status="pinned"
        )

        def corrupt_llm_runner(user: str, system: str) -> str:
            return "This is conversational text without JSON ```json {broken: yes"

        with pytest.raises(json.JSONDecodeError):
            plugin.execute_chain(topic, llm_runner=corrupt_llm_runner)

    def test_creative_chain_llm_runner_invalid_schema_fails(self) -> None:
        """Verifies that an injected LLM runner returning schema-violating JSON raises ValidationError."""
        plugin = EducationTrackPlugin()
        topic = ProductionTopic(
            title="Quantization", raw_context="Notes", status="pinned"
        )

        def invalid_schema_runner(user: str, system: str) -> str:
            # Missing required fields like pain_point, common_belief, hook
            return json.dumps({"incomplete": "data"})

        with pytest.raises(ValidationError):
            plugin.execute_chain(topic, llm_runner=invalid_schema_runner)

    def test_education_track_missing_role_prompt_raises(self) -> None:
        """Verifies that requesting a nonexistent role prompt raises FileNotFoundError."""
        plugin = EducationTrackPlugin()
        with pytest.raises(
            FileNotFoundError,
            match="Prompt template for role 'nonexistent_role' not found",
        ):
            plugin.get_prompt("nonexistent_role")

    def test_education_track_prompt_cache_idempotency(self) -> None:
        """Verifies that get_prompt caches template in memory across repeated calls."""
        plugin = EducationTrackPlugin()
        prompt1 = plugin.get_prompt("strategist")
        prompt2 = plugin.get_prompt("strategist")
        assert prompt1 == prompt2
        assert "Role: Content Strategist" in prompt1

    def test_education_track_missing_config_returns_empty_dict(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Verifies that EducationTrackPlugin.config gracefully returns {} if config.yaml is missing."""
        plugin = EducationTrackPlugin()
        monkeypatch.setattr(plugin, "_dir", tmp_path / "empty_dir")
        assert plugin.config == {}

    def test_education_track_valid_config_loading_and_caching(self) -> None:
        """Verifies that EducationTrackPlugin.config loads and caches real config.yaml."""
        plugin = EducationTrackPlugin()
        conf1 = plugin.config
        conf2 = plugin.config
        assert conf1 is conf2
        assert conf1.get("track_id") == "education"
        assert conf1.get("reading_level") == "6th Grade"

    def test_manual_input_adapter_url_parse_exception_handled(self) -> None:
        """Verifies that an exception during urllib.parse.urlparse is handled gracefully."""
        from content_creation.inputs.manual import ManualInputAdapter

        adapter = ManualInputAdapter()
        with patch(
            "urllib.parse.urlparse", side_effect=ValueError("Mocked URL parse error")
        ):
            topic = adapter.normalize_to_topic(
                title="Exception URL Topic",
                raw_context="Context",
                url="https://broken.domain",
            )
            assert "manual" in topic.tags

    @pytest.mark.parametrize(
        "url,expected_tag",
        [
            ("https://arxiv.org/abs/2501.12948", "arxiv.org"),
            ("http://www.nature.com/articles/s41586-024", "nature.com"),
            ("https://subdomain.huggingface.co/papers/123", "subdomain.huggingface.co"),
            ("not a valid url", None),
            ("", None),
            (None, None),
        ],
    )
    def test_manual_input_adapter_url_parsing_resilience(
        self, url: Optional[str], expected_tag: Optional[str]
    ) -> None:
        """Covers ManualInputAdapter URL domain extraction and resilience to malformed URLs."""
        from content_creation.inputs.manual import ManualInputAdapter

        adapter = ManualInputAdapter()
        topic = adapter.normalize_to_topic(
            title="URL Test Topic",
            raw_context="Context notes",
            url=url,
        )
        assert "manual" in topic.tags
        if expected_tag:
            assert expected_tag in topic.tags
        else:
            # Only "manual" should be present
            assert topic.tags == ["manual"]

    def test_manual_input_adapter_custom_tags_preservation(self) -> None:
        """Verifies that custom tags passed into normalize_to_topic are preserved."""
        from content_creation.inputs.manual import ManualInputAdapter

        adapter = ManualInputAdapter()
        topic = adapter.normalize_to_topic(
            title="Tagged Topic",
            raw_context="Context notes",
            tags=["machine-learning", "transformers"],
            url="https://github.com/vllm-project/vllm",
        )
        assert "machine-learning" in topic.tags
        assert "transformers" in topic.tags
        assert "github.com" in topic.tags
        assert "manual" in topic.tags

    def test_gaming_track_stub_config_and_prompt(self) -> None:
        """Covers GamingTrackStub config property and get_prompt coming_soon NotImplementedError."""
        from content_creation.tracks.gaming.plugin import GamingTrackStub

        stub = GamingTrackStub()
        assert stub.config["track_id"] == "gaming"
        assert stub.config["status"] == "coming_soon"
        with pytest.raises(NotImplementedError, match="coming soon"):
            stub.get_prompt("strategist")


# ============================================================================
# 4. Fault Injection & Concurrency (RISK-007)
# ============================================================================


class TestPhase3AFaultInjectionAndConcurrency:
    """Covers queue persistence degradation, atomic file operations, and concurrent access (RISK-007)."""

    def test_queue_manager_corrupted_json_graceful_degradation(
        self, tmp_path: Path
    ) -> None:
        """Covers RISK-007: Verifies ProductionQueueManager gracefully recovers from corrupted JSON on disk."""
        corrupt_file = tmp_path / "production_queue.json"
        corrupt_file.write_text('{"truncated_json": [', encoding="utf-8")

        # Must NOT crash; logs warning and initializes empty in-memory queue
        queue = ProductionQueueManager(persistence_path=corrupt_file)
        assert len(queue.list_topics()) == 0

        # Adding a topic overwrites corrupt state cleanly with valid JSON
        topic = queue.add_topic(title="Healed Topic", raw_context="Context")
        assert len(queue.list_topics()) == 1

        reloaded = ProductionQueueManager(persistence_path=corrupt_file)
        assert len(reloaded.list_topics()) == 1
        assert reloaded.get_topic(topic.id) is not None

    def test_queue_manager_zero_byte_file_graceful_degradation(
        self, tmp_path: Path
    ) -> None:
        """Covers 0-byte persistence file handling in ProductionQueueManager."""
        empty_file = tmp_path / "empty_queue.json"
        empty_file.write_text("", encoding="utf-8")

        queue = ProductionQueueManager(persistence_path=empty_file)
        assert len(queue.list_topics()) == 0

    def test_queue_manager_whitespace_file_graceful_degradation(
        self, tmp_path: Path
    ) -> None:
        """Covers whitespace-only persistence file handling in ProductionQueueManager."""
        ws_file = tmp_path / "ws_queue.json"
        ws_file.write_text("   \n\t  ", encoding="utf-8")

        queue = ProductionQueueManager(persistence_path=ws_file)
        assert len(queue.list_topics()) == 0

    def test_queue_manager_save_error_logged_gracefully(self, tmp_path: Path) -> None:
        """Verifies that disk persistence failures are caught and logged as warnings."""
        queue_file = tmp_path / "queue.json"
        queue = ProductionQueueManager(persistence_path=queue_file)

        with patch("pathlib.Path.write_text", side_effect=OSError("Disk full")):
            # add_topic should catch exception and not crash
            t = queue.add_topic(title="Disk Full Topic", raw_context="Context")
            assert t.title == "Disk Full Topic"

    def test_queue_manager_clear_unlink_error_handled(self, tmp_path: Path) -> None:
        """Verifies that OSError during persistence file unlinking in clear() is caught."""
        queue_file = tmp_path / "queue.json"
        queue = ProductionQueueManager(persistence_path=queue_file)
        queue.add_topic(title="Topic to Clear", raw_context="Context")

        with patch("pathlib.Path.unlink", side_effect=OSError("Permission denied")):
            # clear should catch OSError and complete in memory
            queue.clear()
            assert len(queue.list_topics()) == 0

    def test_queue_manager_non_list_json_graceful_degradation(
        self, tmp_path: Path
    ) -> None:
        """Covers non-list JSON (e.g. object instead of array) in queue persistence file."""
        invalid_file = tmp_path / "object_queue.json"
        invalid_file.write_text(
            json.dumps({"unexpected": "structure"}), encoding="utf-8"
        )

        queue = ProductionQueueManager(persistence_path=invalid_file)
        assert len(queue.list_topics()) == 0

    def test_queue_manager_atomic_save_and_directory_creation(
        self, tmp_path: Path
    ) -> None:
        """Covers atomic persistence via temporary file replace and recursive parent directory creation."""
        nested_path = tmp_path / "nested" / "sub" / "queue.json"
        assert not nested_path.parent.exists()

        queue = ProductionQueueManager(persistence_path=nested_path)
        topic = queue.add_topic(
            title="Nested Directory Topic", raw_context="Context", pinned=True
        )

        assert nested_path.exists()
        # Verify no orphan .tmp files left in the directory
        tmp_files = list(nested_path.parent.glob("*.tmp"))
        assert len(tmp_files) == 0

        # Verify disk payload is valid JSON and contains the topic
        data = json.loads(nested_path.read_text(encoding="utf-8"))
        assert len(data) == 1
        assert data[0]["id"] == topic.id
        assert data[0]["status"] == "pinned"

    def test_queue_manager_pin_unpin_idempotency_and_missing_keys(
        self, tmp_path: Path
    ) -> None:
        """Verifies pin_topic and unpin_topic state updates, idempotency, and missing ID KeyError."""
        queue_file = tmp_path / "queue.json"
        queue = ProductionQueueManager(persistence_path=queue_file)

        topic = queue.add_topic(title="Topic 1", raw_context="Context")
        assert not topic.is_pinned

        # Pin
        pinned = queue.pin_topic(topic.id)
        assert pinned.is_pinned
        assert pinned.status == "pinned"

        # Double pin (idempotent)
        pinned2 = queue.pin_topic(topic.id)
        assert pinned2.is_pinned

        # Unpin
        unpinned = queue.unpin_topic(topic.id)
        assert not unpinned.is_pinned
        assert unpinned.status == "draft"

        # Missing ID raises KeyError
        with pytest.raises(KeyError, match="Topic nonexistent_id not found"):
            queue.pin_topic("nonexistent_id")

        with pytest.raises(KeyError, match="Topic nonexistent_id not found"):
            queue.unpin_topic("nonexistent_id")

    def test_queue_manager_remove_and_clear_lifecycle(self, tmp_path: Path) -> None:
        """Verifies remove_topic and clear lifecycle operations."""
        queue_file = tmp_path / "queue.json"
        queue = ProductionQueueManager(persistence_path=queue_file)

        t1 = queue.add_topic(title="T1", raw_context="C1")
        t2 = queue.add_topic(title="T2", raw_context="C2")
        assert len(queue.list_topics()) == 2

        # Remove existing topic
        assert queue.remove_topic(t1.id) is True
        assert len(queue.list_topics()) == 1
        assert queue.get_topic(t1.id) is None

        # Remove nonexistent topic
        assert queue.remove_topic("nonexistent_id") is False

        # Clear queue and remove persistence file
        queue.clear()
        assert len(queue.list_topics()) == 0
        assert not queue_file.exists()

    def test_queue_manager_multithreaded_concurrency(self, tmp_path: Path) -> None:
        """Covers RISK-007: Verifies thread-safety and zero data loss under concurrent access."""
        queue_file = tmp_path / "concurrent_queue.json"
        queue = ProductionQueueManager(persistence_path=queue_file)

        num_threads = 16
        topics_per_thread = 5
        errors: List[Exception] = []

        def worker(thread_idx: int) -> None:
            try:
                for i in range(topics_per_thread):
                    should_pin = i % 2 == 0
                    t = queue.add_topic(
                        title=f"Worker {thread_idx} Topic {i}",
                        raw_context=f"Context from thread {thread_idx}",
                        pinned=should_pin,
                    )
                    if not should_pin:
                        queue.pin_topic(t.id)
            except Exception as e:
                errors.append(e)

        threads = [
            threading.Thread(target=worker, args=(i,)) for i in range(num_threads)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0, f"Concurrent worker errors: {errors}"
        total_expected = num_threads * topics_per_thread
        assert len(queue.list_topics()) == total_expected
        assert len(queue.get_pinned_topics()) == total_expected

        # Reload from disk and verify disk persistence matched in-memory state
        reloaded = ProductionQueueManager(persistence_path=queue_file)
        assert len(reloaded.list_topics()) == total_expected

    def test_queue_manager_in_memory_without_persistence(self) -> None:
        """Covers ProductionQueueManager operation when persistence_path is None."""
        queue = ProductionQueueManager(persistence_path=None)
        # Calling load/save directly when persistence_path is None returns early safely
        queue._load_from_disk()
        queue._save_to_disk()
        t = queue.add_topic(title="In Memory Topic", raw_context="Notes")
        assert len(queue.list_topics()) == 1
        assert queue.get_topic(t.id) is not None
        queue.pin_topic(t.id)
        assert queue.get_topic(t.id).is_pinned
        queue.clear()
        assert len(queue.list_topics()) == 0

    def test_queue_manager_empty_title_validation(self) -> None:
        """Verifies ProductionQueueManager.add_topic rejects empty or whitespace titles."""
        queue = ProductionQueueManager()
        with pytest.raises(ValueError, match="Topic title cannot be empty"):
            queue.add_topic(title="   ", raw_context="Valid context")

    def test_queue_manager_filter_by_track_id(self) -> None:
        """Verifies ProductionQueueManager.list_topics filters by track_id."""
        queue = ProductionQueueManager()
        queue.add_topic(title="Edu Topic", raw_context="C", track_id="education")
        queue.add_topic(title="Gaming Topic", raw_context="C", track_id="gaming")
        edu_topics = queue.list_topics(track_id="education")
        assert len(edu_topics) == 1
        assert edu_topics[0].track_id == "education"

    def test_get_production_queue_global_singleton(self) -> None:
        """Verifies global convenience accessor get_production_queue()."""
        from content_creation.tracks.queue import get_production_queue

        q1 = get_production_queue()
        q2 = get_production_queue()
        assert q1 is q2


# ============================================================================
# 5. Stage Contract Integration & Drop-In Verification
# ============================================================================


class TestPhase3AContractIntegrationAndDropIn:
    """Covers Viral Reel Studio drop-in contract verification and lazy import isolation (ERR-034)."""

    def test_viral_reel_studio_exact_contract_payload_verification(self) -> None:
        """Verifies exact schema matching Viral Reel Studio/engine/build_reel.py."""
        cue_sheet = DirectorCueSheet(
            visual_hook_overlay="ATTENTION MECHANISM EXPLAINED",
            scenes=[
                DirectorScene(
                    scene_number=1,
                    visual_cue="Split screen visual showing quadratic complexity vs linear memory",
                    spoken_line="Standard attention scales quadratically with sequence length.",
                    sfx_cue="Glitch hit",
                    vocal_energy="Punchy / high energy",
                    duration_sec=3.5,
                ),
                DirectorScene(
                    scene_number=2,
                    visual_cue="SRAM memory tile diagram animation",
                    spoken_line="FlashAttention chunks memory accesses to avoid GPU HBM latency bottlenecks.",
                    sfx_cue="Digital hum",
                    vocal_energy="Authoritative calm",
                    duration_sec=38.0,
                ),
                DirectorScene(
                    scene_number=3,
                    visual_cue="GitHub repo handle animated lower third with comment prompt",
                    spoken_line="Comment REEL for the implementation notebook.",
                    sfx_cue="Bell chime",
                    vocal_energy="Warm invite",
                    duration_sec=4.5,
                ),
            ],
            target_duration_sec=46,
        )

        payload = cue_sheet.to_viral_reel_studio(title="FlashAttention Deep Dive")

        # 1. Exact top-level contract keys
        assert set(payload.keys()) == {
            "title",
            "visual_hook",
            "voiceover_text",
            "scenes",
        }
        assert payload["title"] == "FlashAttention Deep Dive"
        assert payload["visual_hook"] == "ATTENTION MECHANISM EXPLAINED"

        # 2. Voiceover text aggregation
        expected_voiceover = (
            "Standard attention scales quadratically with sequence length. "
            "FlashAttention chunks memory accesses to avoid GPU HBM latency bottlenecks. "
            "Comment REEL for the implementation notebook."
        )
        assert payload["voiceover_text"] == expected_voiceover

        # 3. Exact scene-level contract keys
        assert len(payload["scenes"]) == 3
        expected_scene_keys = {
            "scene_number",
            "visual_cue",
            "spoken_line",
            "sfx_cue",
            "vocal_energy",
        }
        for idx, scene in enumerate(payload["scenes"], start=1):
            assert set(scene.keys()) == expected_scene_keys
            assert scene["scene_number"] == idx
            assert isinstance(scene["visual_cue"], str)
            assert isinstance(scene["spoken_line"], str)
            assert isinstance(scene["sfx_cue"], str)
            assert isinstance(scene["vocal_energy"], str)

        # 4. JSON serializability round-trip
        serialized = json.dumps(payload, indent=2)
        deserialized = json.loads(serialized)
        assert deserialized == payload

    def test_viral_reel_studio_unicode_and_special_character_preservation(self) -> None:
        """Verifies that quotes, emojis, em-dashes, and math symbols are preserved verbatim in export."""
        cue_sheet = DirectorCueSheet(
            visual_hook_overlay="🔥 O(N²) TO O(N) SPEEDUP 🔥",
            scenes=[
                DirectorScene(
                    scene_number=1,
                    visual_cue='Diagram showing "softmax(QKᵀ/√d)V" with em-dash—and arrows →',
                    spoken_line="Don't compute full N×N attention—use linear tiles!",
                    sfx_cue="Laser zap ⚡",
                    vocal_energy="Punchy",
                )
            ],
            target_duration_sec=40,
        )

        payload = cue_sheet.to_viral_reel_studio(
            title='Transformers: "Scaling" Laws 🚀'
        )
        assert payload["title"] == 'Transformers: "Scaling" Laws 🚀'
        assert "🔥 O(N²) TO O(N) SPEEDUP 🔥" in payload["visual_hook"]
        assert (
            "Don't compute full N×N attention—use linear tiles!"
            in payload["voiceover_text"]
        )

        # Ensure UTF-8 JSON dump / load roundtrip does not corrupt Unicode
        dumped = json.dumps(payload, ensure_ascii=False)
        assert "🚀" in dumped
        assert "⚡" in dumped
        assert "O(N²)" in dumped
        reloaded = json.loads(dumped)
        assert reloaded == payload

    def test_viral_reel_studio_voiceover_text_aggregation_and_spacing(self) -> None:
        """Verifies voiceover text aggregation trims whitespace and skips empty lines cleanly."""
        cue_sheet = DirectorCueSheet(
            visual_hook_overlay="HOOK OVERLAY",
            scenes=[
                DirectorScene(
                    scene_number=1,
                    visual_cue="V1",
                    spoken_line="First sentence.",
                    sfx_cue="S1",
                    vocal_energy="E1",
                ),
                DirectorScene(
                    scene_number=2,
                    visual_cue="V2",
                    spoken_line="   ",
                    sfx_cue="S2",
                    vocal_energy="E2",
                ),  # Blank line
                DirectorScene(
                    scene_number=3,
                    visual_cue="V3",
                    spoken_line="Third sentence.",
                    sfx_cue="S3",
                    vocal_energy="E3",
                ),
            ],
            target_duration_sec=35,
        )
        payload = cue_sheet.to_viral_reel_studio(title="Spacing Test")
        assert payload["voiceover_text"] == "First sentence. Third sentence."

    def test_lazy_registry_resolution_isolated_subprocess(self) -> None:
        """Covers ERR-034: Verifies lazy registries do not import concrete plugins/adapters in a clean process."""
        python_code = (
            "import sys\n"
            "from content_creation.tracks.registry import list_tracks\n"
            "from content_creation.inputs.registry import list_input_adapters\n"
            "tracks = list_tracks()\n"
            "adapters = list_input_adapters()\n"
            "assert 'content_creation.tracks.education.plugin' not in sys.modules, 'Education plugin leaked'\n"
            "assert 'content_creation.tracks.gaming.plugin' not in sys.modules, 'Gaming plugin leaked'\n"
            "assert 'content_creation.inputs.manual' not in sys.modules, 'Manual adapter leaked'\n"
            "assert 'content_creation.inputs.rss' not in sys.modules, 'RSS adapter leaked'\n"
            "import content_creation.tracks\n"
            "import content_creation.inputs\n"
            "assert 'content_creation.tracks.education.plugin' not in sys.modules, 'Education plugin leaked after package import'\n"
            "assert 'content_creation.inputs.manual' not in sys.modules, 'Manual adapter leaked after package import'\n"
            "print('LAZY_VERIFIED')\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", python_code],
            capture_output=True,
            text=True,
            check=False,
        )
        assert (
            proc.returncode == 0
        ), f"Subprocess failed with stderr:\n{proc.stderr}\nstdout:\n{proc.stdout}"
        assert "LAZY_VERIFIED" in proc.stdout

    @pytest.mark.xfail(
        strict=True,
        reason="ERR-038: ContentIntelligenceService leaked topic_id loop variable skips priority sorting",
    )
    def test_upstream_content_intelligence_loop_variable_leak_priority_sorting(
        self, tmp_path: Path
    ) -> None:
        """Covers ERR-038: Out-of-scope upstream defect in ContentIntelligenceService candidate sorting.

        When briefs have valid topic_ids, 'if not topic_id:' at line 127 evaluates to False
        because topic_id was set in the candidate loop, skipping sorting and slicing.
        """
        from content_creation.application.content_intelligence_service import (
            ContentIntelligenceService,
        )
        from content_creation.models.brief import Brief
        from content_creation.models.topic import ScoredTopicItem

        service = ContentIntelligenceService()

        brief_high = Brief(
            topic_id="topic-high",
            why_it_matters="High priority topic",
            plain_english_summary=["Bullet 1", "Bullet 2", "Bullet 3"],
            student_takeaway="Takeaway",
            analogy="Analogy",
            limitation="Limit",
            audience_fit="Fit",
            recommended_formats=["short_video"],
            source_url="https://example.com/high",
            review_status="approved",
            generated_at="2026-11-22T10:00:00Z",
        )
        brief_low = Brief(
            topic_id="topic-low",
            why_it_matters="Low priority topic",
            plain_english_summary=["Bullet 1", "Bullet 2", "Bullet 3"],
            student_takeaway="Takeaway",
            analogy="Analogy",
            limitation="Limit",
            audience_fit="Fit",
            recommended_formats=["short_video"],
            source_url="https://example.com/low",
            review_status="approved",
            generated_at="2026-11-22T10:00:00Z",
        )

        scored_high = ScoredTopicItem(
            id="topic-high",
            title="High Topic",
            raw_text="High context notes",
            source_url="https://example.com/high",
            priority_score=95.0,
        )
        scored_low = ScoredTopicItem(
            id="topic-low",
            title="Low Topic",
            raw_text="Low context notes",
            source_url="https://example.com/low",
            priority_score=40.0,
        )

        scored_map = {"topic-high": scored_high, "topic-low": scored_low}

        with patch(
            "content_creation.application.content_intelligence_service.ContentIntelligenceGenerator"
        ) as mock_gen_cls:
            mock_generator = MagicMock()
            mock_gen_cls.return_value = mock_generator

            mock_storage = MagicMock()
            # Feed low priority first, high priority second
            mock_storage.list_briefs.return_value = [brief_low, brief_high]
            mock_storage.get_scored.side_effect = lambda tid: scored_map.get(tid)
            mock_storage.content_intelligence_dir = tmp_path

            mock_workflow = MagicMock()
            mock_workflow.stage_completed.return_value = False

            ctx = MagicMock(
                storage=mock_storage,
                workflow=mock_workflow,
                prompt_registry=MagicMock(),
            )

            # Request top_n=1: with correct sorting, only topic-high should be processed
            result = service.run(ctx, top_n=1, api_key="test-key", rate_limit_delay=0.0)

            # Under the bug (ERR-038), generated_count is 2 because candidates were not sliced to top_n=1
            assert result.generated_count == 1
            mock_generator.generate.assert_called_once()
            assert (
                mock_generator.generate.call_args[1]["brief"].topic_id == "topic-high"
            )


# ============================================================================
# 6. Registry Mechanics & Convenience Facades
# ============================================================================


class TestPhase3ARegistriesAndConvenience:
    """Covers dynamic registration, metadata access, caching, and convenience facades for registries."""

    def test_track_registry_metadata_and_convenience_functions(self) -> None:
        """Verifies TrackRegistry query methods, caching, and module-level helper functions."""
        reg = track_reg.TrackRegistry()
        # get_track_metadata
        edu_meta = reg.get_track_metadata("education")
        assert edu_meta is not None
        assert edu_meta.id == "education"
        assert reg.get_track_metadata("nonexistent") is None

        # is_loaded
        assert not reg.is_loaded("education")
        plugin = reg.load_track("education")
        assert reg.is_loaded("education")
        # Second load returns cached instance
        assert reg.load_track("education") is plugin

        # Missing track raises KeyError
        with pytest.raises(KeyError, match="Track 'nonexistent' not found"):
            reg.load_track("nonexistent")

        # Dynamic registration
        custom_meta = TrackMetadata(id="custom", name="Custom", description="Desc")
        reg.register(
            track_id="custom",
            module_path="content_creation.tracks.education.plugin",
            class_name="EducationTrackPlugin",
            metadata=custom_meta,
        )
        assert reg.get_track_metadata("custom") is not None
        assert len(reg.list_tracks()) == 3

        # Clear resets to default
        reg.clear()
        assert len(reg.list_tracks()) == 2
        assert reg.get_track_metadata("custom") is None

        # Module-level convenience functions
        assert len(track_reg.list_tracks()) >= 2
        assert track_reg.get_track_metadata("education") is not None
        assert track_reg.get_track_registry() is not None
        # load_track and is_track_loaded
        loaded_plugin = track_reg.load_track("education")
        assert track_reg.is_track_loaded("education")
        assert loaded_plugin.metadata.id == "education"

    def test_input_registry_metadata_and_convenience_functions(self) -> None:
        """Verifies InputAdapterRegistry query methods, caching, and module-level helper functions."""
        reg = input_reg.InputAdapterRegistry()
        # get_adapter_metadata
        manual_meta = reg.get_adapter_metadata("manual")
        assert manual_meta is not None
        assert manual_meta.id == "manual"
        assert reg.get_adapter_metadata("nonexistent") is None

        # is_loaded
        assert not reg.is_loaded("manual")
        adapter = reg.get_adapter("manual")
        assert reg.is_loaded("manual")
        # Second call returns cached instance
        assert reg.get_adapter("manual") is adapter

        # Missing adapter raises KeyError
        with pytest.raises(KeyError, match="Input adapter 'nonexistent' not found"):
            reg.get_adapter("nonexistent")

        # Dynamic registration
        custom_meta = InputMetadata(
            id="custom", name="Custom Input", description="Desc"
        )
        reg.register(
            adapter_id="custom",
            module_path="content_creation.inputs.manual",
            class_name="ManualInputAdapter",
            metadata=custom_meta,
        )
        assert reg.get_adapter_metadata("custom") is not None
        assert len(reg.list_adapters()) == 3

        # Clear resets to default
        reg.clear()
        assert len(reg.list_adapters()) == 2
        assert reg.get_adapter_metadata("custom") is None

        # Module-level convenience functions
        assert len(input_reg.list_input_adapters()) >= 2
        assert input_reg.get_adapter_metadata("manual") is not None
        assert input_reg.get_input_registry() is not None
        loaded_adapter = input_reg.get_input_adapter("manual")
        assert input_reg.is_adapter_loaded("manual")
        assert loaded_adapter.metadata.id == "manual"
