"""Education Track Plugin implementation.

Implements the EducationTrackPlugin conforming to TrackPlugin interface,
loading track configurations and running the 3-role convergent creative chain
(Strategist -> Writer -> Director).
"""

import json
import logging
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple, cast
import yaml  # type: ignore[import-untyped]

from content_creation.tracks.base import ProductionTopic, TrackMetadata, TrackPlugin
from content_creation.tracks.education.models import (
    DirectorCueSheet,
    DirectorScene,
    StrategistOutput,
    ThreeStepHook,
    WriterOutput,
    export_to_viral_reel_studio,
)
from content_creation.tracks.education.prompt_overlay import compose_overlay_prompt

logger = logging.getLogger(__name__)


def _invoke_llm_runner(
    llm_runner: Callable[..., str],
    user_prompt: str,
    composed_system: str,
    role: str,
) -> str:
    """Invokes llm_runner, passing role keyword argument if accepted, otherwise 2 positional args."""
    import inspect
    try:
        sig = inspect.signature(llm_runner)
        accepts_kwargs = any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
        if "role" in sig.parameters or accepts_kwargs:
            return llm_runner(user_prompt, composed_system, role=role)
    except Exception:
        pass
    return llm_runner(user_prompt, composed_system)


class EducationTrackPlugin(TrackPlugin):
    """Active Track Plugin for ML/AI Educational Assets."""

    def __init__(self) -> None:
        self._dir = Path(__file__).resolve().parent
        self._config_cache: Optional[Dict[str, Any]] = None
        self._prompt_cache: Dict[str, str] = {}

    @property
    def metadata(self) -> TrackMetadata:
        return TrackMetadata(
            id="education",
            name="Education",
            description="ML/AI educational content grounded in research for students and engineers",
            status="active",
            version="1.0.0",
            default_mode="manual",
            supported_modes=["manual", "rss"],
            output_formats=["script", "cue_sheet", "viral_reel_json"],
        )

    @property
    def config(self) -> Dict[str, Any]:
        """Loads and caches config.yaml with explicit UTF-8 encoding."""
        if self._config_cache is None:
            config_path = self._dir / "config.yaml"
            if config_path.exists():
                text = config_path.read_text(encoding="utf-8")
                self._config_cache = yaml.safe_load(text) or {}
            else:
                self._config_cache = {}
        return self._config_cache

    def get_prompt(self, role_name: str) -> str:
        """Loads prompt template for a specific role with explicit UTF-8 encoding."""
        clean_role = role_name.lower().strip()
        if clean_role in self._prompt_cache:
            return self._prompt_cache[clean_role]

        prompt_path = self._dir / "prompts" / f"{clean_role}.md"
        if not prompt_path.exists():
            raise FileNotFoundError(
                f"Prompt template for role '{role_name}' not found at {prompt_path}"
            )

        content = prompt_path.read_text(encoding="utf-8")
        self._prompt_cache[clean_role] = content
        return content

    def execute_chain(
        self,
        topic: ProductionTopic,
        llm_runner: Optional[Callable[[str, str], str]] = None,
        **kwargs: Any,
    ) -> Tuple[StrategistOutput, WriterOutput, DirectorCueSheet]:
        """Executes the convergent 3-role creative chain: Strategist -> Writer -> Director.

        Precondition:
            The topic MUST have status == 'pinned'. Unpinned topics are strictly rejected
            at this gate to isolate the LLM chain from uncurated ideas.

        Args:
            topic: The ProductionTopic to synthesize.
            llm_runner: Optional callable (prompt, system_instruction) -> json_str for custom/mock LLM.

        Returns:
            A tuple of (StrategistOutput, WriterOutput, DirectorCueSheet).
        """
        # Strict Gate Check: Item 2 Requirement
        if not topic.is_pinned:
            raise ValueError(
                f"Topic '{topic.display_label}' (ID: {topic.id}) must be in PINNED status "
                f"before entering the creative chain. Current status: '{topic.status}'."
            )

        logger.info("Executing Education creative chain for topic: '%s'", topic.display_label)

        evidence_bundle = kwargs.get("evidence_bundle")
        operator_instruction = kwargs.get("operator_instruction")
        voice_style_path = kwargs.get("voice_style_path")
        domain_plugin = kwargs.get("domain_plugin")
        weights = kwargs.get("weights")

        # 1. Run Role 1: Strategist
        strategist_output = self._run_strategist(
            topic,
            llm_runner,
            evidence_bundle=evidence_bundle,
            operator_instruction=operator_instruction,
            voice_style_path=voice_style_path,
            domain_plugin=domain_plugin,
            weights=weights,
        )

        # 2. Run Role 2: Writer
        writer_output = self._run_writer(
            topic,
            strategist_output,
            llm_runner,
            evidence_bundle=evidence_bundle,
            operator_instruction=operator_instruction,
            voice_style_path=voice_style_path,
            domain_plugin=domain_plugin,
            weights=weights,
        )

        # 3. Run Role 3: Director
        director_output = self._run_director(
            topic,
            writer_output,
            llm_runner,
            evidence_bundle=evidence_bundle,
            operator_instruction=operator_instruction,
            voice_style_path=voice_style_path,
            domain_plugin=domain_plugin,
            weights=weights,
        )

        return strategist_output, writer_output, director_output

    def _run_strategist(
        self,
        topic: ProductionTopic,
        llm_runner: Optional[Callable[[str, str], str]],
        evidence_bundle: Optional[Any] = None,
        operator_instruction: Optional[str] = None,
        voice_style_path: Optional[Any] = None,
        domain_plugin: Optional[Any] = None,
        weights: Optional[Any] = None,
    ) -> StrategistOutput:
        """Executes Role 1: Strategist to determine tension, angle, and 3-step hook."""
        prompt_template = self.get_prompt("strategist")
        user_prompt = (
            f"Topic Title: {topic.title}\n"
            f"Raw Context & Notes:\n{topic.raw_context}\n"
            f"Tags: {', '.join(topic.tags)}\n"
        )

        if llm_runner:
            composed_system = compose_overlay_prompt(
                base_prompt=prompt_template,
                voice_style_path=voice_style_path,
                evidence_bundle=evidence_bundle,
                operator_instruction=operator_instruction,
                role="strategist",
                domain_plugin=domain_plugin,
                weights=weights,
            )
            raw_response = _invoke_llm_runner(
                llm_runner, user_prompt, composed_system, role="strategist"
            )
            parsed_json = self._extract_json(raw_response)
            return StrategistOutput(**parsed_json)

        # Deterministic fallback when running offline or without an injected LLM runner
        return self._generate_fallback_strategist(topic)

    def _run_writer(
        self,
        topic: ProductionTopic,
        strategist: StrategistOutput,
        llm_runner: Optional[Callable[[str, str], str]],
        evidence_bundle: Optional[Any] = None,
        operator_instruction: Optional[str] = None,
        voice_style_path: Optional[Any] = None,
        domain_plugin: Optional[Any] = None,
        weights: Optional[Any] = None,
    ) -> WriterOutput:
        """Executes Role 2: Writer to produce the 35-55s spoken script."""
        prompt_template = self.get_prompt("writer")
        user_prompt = (
            f"Topic Title: {topic.title}\n"
            f"Strategist Tension & Hook:\n{strategist.model_dump_json(indent=2)}\n"
        )

        if llm_runner:
            composed_system = compose_overlay_prompt(
                base_prompt=prompt_template,
                voice_style_path=voice_style_path,
                evidence_bundle=evidence_bundle,
                operator_instruction=operator_instruction,
                role="writer",
                domain_plugin=domain_plugin,
                weights=weights,
            )
            raw_response = _invoke_llm_runner(
                llm_runner, user_prompt, composed_system, role="writer"
            )
            parsed_json = self._extract_json(raw_response)
            return WriterOutput(**parsed_json)

        return self._generate_fallback_writer(topic, strategist, evidence_bundle=evidence_bundle)

    def _run_director(
        self,
        topic: ProductionTopic,
        writer: WriterOutput,
        llm_runner: Optional[Callable[[str, str], str]],
        evidence_bundle: Optional[Any] = None,
        operator_instruction: Optional[str] = None,
        voice_style_path: Optional[Any] = None,
        domain_plugin: Optional[Any] = None,
        weights: Optional[Any] = None,
    ) -> DirectorCueSheet:
        """Executes Role 3: Director to produce the Production Cue Sheet."""
        prompt_template = self.get_prompt("director")
        user_prompt = (
            f"Topic Title: {topic.title}\n"
            f"Writer Script & CTA:\n{writer.model_dump_json(indent=2)}\n"
        )

        if llm_runner:
            composed_system = compose_overlay_prompt(
                base_prompt=prompt_template,
                voice_style_path=voice_style_path,
                evidence_bundle=evidence_bundle,
                operator_instruction=operator_instruction,
                role="director",
                domain_plugin=domain_plugin,
                weights=weights,
            )
            raw_response = _invoke_llm_runner(
                llm_runner, user_prompt, composed_system, role="director"
            )
            parsed_json = self._extract_json(raw_response)
            return DirectorCueSheet(**parsed_json)

        return self._generate_fallback_director(topic, writer)

    def _extract_json(self, text: str) -> Dict[str, Any]:
        """Safely parses JSON response, stripping markdown fences if present."""
        cleaned = text.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        elif cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        result = json.loads(cleaned.strip())
        if isinstance(result, dict):
            return cast(Dict[str, Any], result)
        return {}

    def _generate_fallback_strategist(self, topic: ProductionTopic) -> StrategistOutput:
        """Deterministic fallback strategist output for tests and offline execution."""
        return StrategistOutput(
            pain_point=f"Students struggle with understanding the core intuition behind {topic.title}.",
            common_belief=f"Most tutorials assume you need weeks of math theory before using {topic.title}.",
            contrarian_reality=f"You can master {topic.title} by understanding one single mental model.",
            proof_hit=f"Benchmarks demonstrate a 3x throughput improvement with 40% lower memory footprint.",
            target_emotion="revelation",
            hook=ThreeStepHook(
                context_lean=f"If you are learning modern AI architectures like {topic.title},",
                scroll_stop_interjection="wait, pause for 10 seconds.",
                contrarian_snapback=f"Almost everyone implements {topic.title} completely backwards.",
            ),
        )

    def _generate_fallback_writer(
        self,
        topic: ProductionTopic,
        strategist: StrategistOutput,
        evidence_bundle: Optional[Any] = None,
    ) -> WriterOutput:
        """Deterministic fallback writer output for tests and offline execution."""
        hook = strategist.full_hook
        citation = ""
        if evidence_bundle and getattr(evidence_bundle, "items", None):
            first_id = evidence_bundle.items[0].evidence_id
            citation = f" [{first_id}]"

        body = (
            f"Here is why: {strategist.common_belief} But in production{citation}, {strategist.contrarian_reality} "
            f"Think of it like a cache hierarchy in hardware. Instead of recalculating every weight, "
            f"you reuse intermediate activations. That simple shift is how {strategist.proof_hit}."
        )
        cta = "Drop a comment with REEL to get the code walkthrough and implementation notes."
        full = f"{hook} {body} {cta}"
        words = len(full.split())
        return WriterOutput(
            hook_spoken=hook,
            body_spoken=body,
            call_to_action=cta,
            estimated_duration_sec=42,
            full_script=full,
            word_count=words,
            key_takeaway=f"Understand {topic.title} via cache reuse intuition rather than raw matrix math.",
        )

    def _generate_fallback_director(
        self,
        topic: ProductionTopic,
        writer: WriterOutput,
    ) -> DirectorCueSheet:
        """Deterministic fallback director output for tests and offline execution."""
        words = topic.title.upper().split()[:4]
        overlay = " ".join(words) if words else "STOP SCROLLING NOW"
        scenes = [
            DirectorScene(
                scene_number=1,
                visual_cue=f"Dynamic kinetic typography showing '{overlay}' with glitch background",
                spoken_line=writer.hook_spoken,
                sfx_cue="Digital riser + sharp whoosh",
                vocal_energy="Punchy / high energy",
                duration_sec=4.5,
            ),
            DirectorScene(
                scene_number=2,
                visual_cue="Screen capture of terminal benchmark visualizing memory allocation comparison",
                spoken_line=writer.body_spoken,
                sfx_cue="Subtle background hum + soft click",
                vocal_energy="Authoritative calm",
                duration_sec=32.0,
            ),
            DirectorScene(
                scene_number=3,
                visual_cue="Animated end-screen card with GitHub repo handle and comment prompt",
                spoken_line=writer.call_to_action,
                sfx_cue="Bell chime",
                vocal_energy="Warm invite",
                duration_sec=5.5,
            ),
        ]
        return DirectorCueSheet(
            visual_hook_overlay=overlay,
            scenes=scenes,
            target_duration_sec=42,
        )
