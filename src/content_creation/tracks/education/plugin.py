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

from content_creation.contracts.agency import (
    DirectorStoryboardContract,
    DirectorVisualCueContract,
    DomainPluginContract,
    EvaluationWeightsContract,
    SectionRevisionContract,
    StrategistCritiqueContract,
)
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


class CreativeChainResult(tuple):
    """Result of EducationTrackPlugin.execute_chain.

    Subclasses a 3-tuple (strategist, writer, director) to ensure 100% backward
    compatibility with existing code unpacking 3 items, while exposing critique,
    revision_count, and storyboard as named attributes.
    """

    def __new__(
        cls,
        strategist: StrategistOutput,
        writer: WriterOutput,
        director: DirectorCueSheet,
        critique: Optional[StrategistCritiqueContract] = None,
        revision_count: int = 0,
        storyboard: Optional[DirectorStoryboardContract] = None,
    ) -> "CreativeChainResult":
        instance = super().__new__(cls, (strategist, writer, director))
        instance.strategist = strategist
        instance.writer = writer
        instance.director = director
        instance.critique = critique
        instance.revision_count = revision_count
        instance.storyboard = storyboard
        return instance

    def __repr__(self) -> str:
        return (
            f"CreativeChainResult(strategist={self.strategist!r}, writer={self.writer!r}, "
            f"director={self.director!r}, critique={self.critique!r}, revision_count={self.revision_count!r}, "
            f"storyboard={self.storyboard!r})"
        )


def _storyboard_to_cue_sheet(storyboard: DirectorStoryboardContract) -> DirectorCueSheet:
    """Converts a validated DirectorStoryboardContract to legacy DirectorCueSheet."""
    scenes = [
        DirectorScene(
            scene_number=cue.beat_index,
            visual_cue=f"[{cue.visual_type.upper()}] {cue.visual_description}",
            spoken_line=cue.spoken_line,
            sfx_cue="Digital riser + sharp whoosh" if cue.beat_index == 1 else "Subtle background hum",
            vocal_energy="Punchy / high energy" if cue.beat_index == 1 else "Authoritative calm",
            duration_sec=round(cue.end_second - cue.start_second, 1),
        )
        for cue in storyboard.cues
    ]
    return DirectorCueSheet(
        visual_hook_overlay=storyboard.opening_visual_hook[:50],
        scenes=scenes,
        target_duration_sec=round(storyboard.total_duration_seconds),
    )


def _cue_sheet_to_storyboard(cue_sheet: DirectorCueSheet) -> DirectorStoryboardContract:
    """Converts a DirectorCueSheet to a validated DirectorStoryboardContract."""
    hook = cue_sheet.visual_hook_overlay.strip()
    if len(hook) < 15:
        hook = f"Text overlay: {hook} displayed across high-contrast technical visual"

    cues: List[DirectorVisualCueContract] = []
    current_time = 0.0
    for idx, scene in enumerate(cue_sheet.scenes, start=1):
        duration = float(getattr(scene, "duration_sec", 4.0)) or 4.0
        start = current_time
        end = round(start + duration, 2)
        current_time = end

        desc = (scene.visual_cue or "").strip()
        if len(desc) < 15:
            desc = f"Concrete visual presentation: {desc or 'on-screen visual breakdown'}"

        cues.append(
            DirectorVisualCueContract(
                beat_index=idx,
                start_second=start,
                end_second=end,
                spoken_line=scene.spoken_line or "Spoken line",
                visual_type="text_overlay" if idx == 1 else "diagram",
                visual_description=desc,
                on_screen_text=(cue_sheet.visual_hook_overlay if idx == 1 else "")[:80],
            )
        )

    return DirectorStoryboardContract(
        opening_visual_hook=hook,
        cues=tuple(cues),
        total_duration_seconds=current_time,
    )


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
    ) -> CreativeChainResult:
        """Executes the convergent 3-role creative chain: Strategist -> Writer (with Critique Loop) -> Director.

        Precondition:
            The topic MUST have status == 'pinned'. Unpinned topics are strictly rejected
            at this gate to isolate the LLM chain from uncurated ideas.

        Args:
            topic: The ProductionTopic to synthesize.
            llm_runner: Optional callable (prompt, system_instruction) -> json_str for custom/mock LLM.
            **kwargs: Additional parameters including domain_plugin, weights, max_revisions, evidence_bundle.

        Returns:
            A CreativeChainResult (subclass of 3-tuple) containing:
            (strategist_output, writer_output, director_output), with .critique and .revision_count.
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
        max_revisions = int(kwargs.get("max_revisions", 2))

        # 1. Run Role 1: Strategist (Angle, Tension & Hook)
        strategist_output = self._run_strategist(
            topic,
            llm_runner,
            evidence_bundle=evidence_bundle,
            operator_instruction=operator_instruction,
            voice_style_path=voice_style_path,
            domain_plugin=domain_plugin,
            weights=weights,
        )

        # 2. Iterative Writer -> Strategist Critique -> Writer Loop
        writer_output = self._run_writer(
            topic,
            strategist_output,
            llm_runner,
            evidence_bundle=evidence_bundle,
            operator_instruction=operator_instruction,
            voice_style_path=voice_style_path,
            domain_plugin=domain_plugin,
            weights=weights,
            critique=None,
            previous_draft=None,
        )

        critique = self._run_strategist_critique(
            topic,
            strategist_output,
            writer_output,
            llm_runner,
            domain_plugin=domain_plugin,
            weights=weights,
        )

        revision_count = 0
        best_writer = writer_output
        best_critique = critique

        while not critique.approved and revision_count < max_revisions:
            revision_count += 1
            logger.info(
                "Writer draft rejected (score=%.2f, effective=%.2f < threshold=%.1f). Starting revision %d/%d.",
                critique.weighted_score,
                critique.effective_score,
                critique.approval_threshold,
                revision_count,
                max_revisions,
            )

            # Writer revision pass with gradient
            revised_writer = self._run_writer(
                topic,
                strategist_output,
                llm_runner,
                evidence_bundle=evidence_bundle,
                operator_instruction=operator_instruction,
                voice_style_path=voice_style_path,
                domain_plugin=domain_plugin,
                weights=weights,
                critique=critique,
                previous_draft=writer_output,
            )
            writer_output = revised_writer

            # Audit revised draft
            critique = self._run_strategist_critique(
                topic,
                strategist_output,
                writer_output,
                llm_runner,
                domain_plugin=domain_plugin,
                weights=weights,
            )

            if critique.effective_score > best_critique.effective_score:
                best_writer = writer_output
                best_critique = critique

            if critique.approved:
                logger.info(
                    "Writer draft approved on revision %d (score=%.2f, effective=%.2f >= threshold=%.1f).",
                    revision_count,
                    critique.weighted_score,
                    critique.effective_score,
                    critique.approval_threshold,
                )
                break

        if not critique.approved:
            logger.warning(
                "Critique loop terminated at max_revisions=%d without approval. "
                "Using best scoring draft (score=%.2f, effective=%.2f).",
                max_revisions,
                best_critique.weighted_score,
                best_critique.effective_score,
            )
            final_writer = best_writer
            final_critique = best_critique
        else:
            final_writer = writer_output
            final_critique = critique

        # 3. Run Role 3: Director
        director_output, storyboard_output = self._run_director(
            topic,
            final_writer,
            llm_runner,
            evidence_bundle=evidence_bundle,
            operator_instruction=operator_instruction,
            voice_style_path=voice_style_path,
            domain_plugin=domain_plugin,
            weights=weights,
        )

        return CreativeChainResult(
            strategist=strategist_output,
            writer=final_writer,
            director=director_output,
            critique=final_critique,
            revision_count=revision_count,
            storyboard=storyboard_output,
        )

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

    def _run_strategist_critique(
        self,
        topic: ProductionTopic,
        strategist: StrategistOutput,
        writer: WriterOutput,
        llm_runner: Optional[Callable[..., str]],
        domain_plugin: Optional[DomainPluginContract] = None,
        weights: Optional[EvaluationWeightsContract] = None,
    ) -> StrategistCritiqueContract:
        """Executes quantitative audit of writer's draft against active weights and threshold."""
        active_weights = (
            weights
            if weights is not None
            else (domain_plugin.default_weights if domain_plugin else EvaluationWeightsContract())
        ).normalized()
        thresh = domain_plugin.approval_threshold if domain_plugin else 7.5

        # Scan draft for banned patterns / clichés
        banned = list(domain_plugin.banned_patterns) if domain_plugin and domain_plugin.banned_patterns else [
            "wait, pause for 10 seconds",
            "in today's rapidly evolving",
            "delve into",
            "game-changer",
            "from alan turing to chatgpt",
            "unlock the power of",
            "almost everyone implements",
        ]
        full_text = f"{writer.hook_spoken} {writer.body_spoken} {writer.call_to_action} {writer.full_script}".lower()
        cliche_count = sum(1 for p in banned if p.lower() in full_text)

        # Calculate pacing overflow outside [25.0, 65.0] seconds
        est_sec = float(getattr(writer, "estimated_duration_sec", 0.0))
        if est_sec <= 0.0 and getattr(writer, "word_count", 0) > 0:
            est_sec = round(writer.word_count / 2.25, 2)
        elif est_sec <= 0.0 and writer.full_script:
            est_sec = round(len(writer.full_script.split()) / 2.25, 2)

        if est_sec < 25.0:
            pacing_overflow = round(25.0 - est_sec, 2)
        elif est_sec > 65.0:
            pacing_overflow = round(est_sec - 65.0, 2)
        else:
            pacing_overflow = 0.0

        if llm_runner:
            prompt_template = self.get_prompt("strategist_critique")
            user_prompt = (
                f"Topic Title: {topic.title}\n"
                f"Strategist Strategic Tension & Hook:\n{strategist.model_dump_json(indent=2)}\n\n"
                f"Writer Spoken Script Draft:\n"
                f"Hook: {writer.hook_spoken}\n"
                f"Body: {writer.body_spoken}\n"
                f"Call to Action: {writer.call_to_action}\n"
                f"Full Script: {writer.full_script}\n"
                f"Word Count: {writer.word_count} words\n"
            )
            composed_system = compose_overlay_prompt(
                base_prompt=prompt_template,
                role="strategist",
                domain_plugin=domain_plugin,
                weights=active_weights,
            )
            raw_response = _invoke_llm_runner(
                llm_runner, user_prompt, composed_system, role="strategist_critique"
            )
            try:
                parsed_json = self._extract_json(raw_response)
                if any(k in parsed_json for k in ("hook_tension_score", "hook_tension")):
                    hook_score = float(parsed_json.get("hook_tension_score", parsed_json.get("hook_tension", 7.5)))
                    info_score = float(parsed_json.get("info_density_score", parsed_json.get("info_density", 7.5)))
                    value_score = float(parsed_json.get("value_delta_score", parsed_json.get("value_delta", 7.5)))
                    tech_score = float(parsed_json.get("technical_precision_score", parsed_json.get("technical_precision", 7.5)))

                    failing_raw = parsed_json.get("failing_sections", [])
                    failing_sections = []
                    for item in failing_raw:
                        if isinstance(item, dict) and "section" in item and "issue" in item and "concrete_fix" in item:
                            failing_sections.append(
                                SectionRevisionContract(
                                    section=item["section"],
                                    issue=item["issue"],
                                    concrete_fix=item["concrete_fix"],
                                )
                            )
                        elif isinstance(item, SectionRevisionContract):
                            failing_sections.append(item)

                    rev_instr = parsed_json.get("revision_instructions", "")
                    sentiment = parsed_json.get("sentiment_summary", "")

                    dot_product = (
                        hook_score * active_weights.hook_tension
                        + info_score * active_weights.info_density
                        + value_score * active_weights.value_delta
                        + tech_score * active_weights.technical_precision
                    )
                    if round(dot_product, 2) < thresh and not failing_sections and not rev_instr.strip():
                        rev_instr = "Refine draft to improve hook tension and technical depth."

                    return StrategistCritiqueContract.from_scores(
                        hook_tension_score=hook_score,
                        info_density_score=info_score,
                        value_delta_score=value_score,
                        technical_precision_score=tech_score,
                        applied_weights=active_weights,
                        approval_threshold=thresh,
                        sentiment_summary=sentiment,
                        failing_sections=tuple(failing_sections),
                        revision_instructions=rev_instr,
                        cliche_count=cliche_count,
                        pacing_overflow_seconds=pacing_overflow,
                    )
            except Exception as exc:
                logger.warning(
                    "Failed to parse Strategist critique response from LLM: %s. Falling back to deterministic critique.",
                    exc,
                )

        return self._generate_fallback_critique(topic, writer, domain_plugin=domain_plugin, weights=weights)

    def _generate_fallback_critique(
        self,
        topic: ProductionTopic,
        writer: WriterOutput,
        domain_plugin: Optional[DomainPluginContract] = None,
        weights: Optional[EvaluationWeightsContract] = None,
    ) -> StrategistCritiqueContract:
        """Deterministic baseline critique for offline execution."""
        active_weights = (
            weights
            if weights is not None
            else (domain_plugin.default_weights if domain_plugin else EvaluationWeightsContract())
        ).normalized()
        thresh = domain_plugin.approval_threshold if domain_plugin else 7.5

        # Scan draft for banned patterns / clichés
        banned = list(domain_plugin.banned_patterns) if domain_plugin and domain_plugin.banned_patterns else [
            "wait, pause for 10 seconds",
            "in today's rapidly evolving",
            "delve into",
            "game-changer",
            "from alan turing to chatgpt",
            "unlock the power of",
            "almost everyone implements",
        ]
        full_text = f"{writer.hook_spoken} {writer.body_spoken} {writer.call_to_action} {writer.full_script}".lower()
        cliche_count = sum(1 for p in banned if p.lower() in full_text)

        # Calculate pacing overflow outside [25.0, 65.0] seconds
        est_sec = float(getattr(writer, "estimated_duration_sec", 0.0))
        if est_sec <= 0.0 and getattr(writer, "word_count", 0) > 0:
            est_sec = round(writer.word_count / 2.25, 2)
        elif est_sec <= 0.0 and writer.full_script:
            est_sec = round(len(writer.full_script.split()) / 2.25, 2)

        if est_sec < 25.0:
            pacing_overflow = round(25.0 - est_sec, 2)
        elif est_sec > 65.0:
            pacing_overflow = round(est_sec - 65.0, 2)
        else:
            pacing_overflow = 0.0

        hook_score = 8.5
        info_score = 8.0
        value_score = 8.0
        tech_score = 8.5

        dot_product = (
            hook_score * active_weights.hook_tension
            + info_score * active_weights.info_density
            + value_score * active_weights.value_delta
            + tech_score * active_weights.technical_precision
        )
        approved = round(dot_product, 2) >= thresh
        rev_instr = "" if approved else "Elevate hook tension and technical depth to clear the high approval threshold."

        return StrategistCritiqueContract.from_scores(
            hook_tension_score=hook_score,
            info_density_score=info_score,
            value_delta_score=value_score,
            technical_precision_score=tech_score,
            applied_weights=active_weights,
            approval_threshold=thresh,
            sentiment_summary="Deterministic baseline audit: Hook tension and technical precision meet standards.",
            failing_sections=(),
            revision_instructions=rev_instr,
            cliche_count=cliche_count,
            pacing_overflow_seconds=pacing_overflow,
        )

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
        critique: Optional[StrategistCritiqueContract] = None,
        previous_draft: Optional[WriterOutput] = None,
    ) -> WriterOutput:
        """Executes Role 2: Writer to produce the 35-55s spoken script."""
        prompt_template = self.get_prompt("writer")
        user_prompt = (
            f"Topic Title: {topic.title}\n"
            f"Strategist Tension & Hook:\n{strategist.model_dump_json(indent=2)}\n"
        )

        if critique is not None and previous_draft is not None:
            failing_str = "\n".join(
                f"- Section [{f.section.upper()}]: Issue: {f.issue} -> Fix: {f.concrete_fix}"
                for f in critique.failing_sections
            ) or "- Address low-scoring dimensions"
            user_prompt += (
                f"\n\n--- PREVIOUS WRITER DRAFT (Score: {critique.weighted_score:.2f}/10.0, FAILED APPROVAL) ---\n"
                f"Hook: {previous_draft.hook_spoken}\n"
                f"Body: {previous_draft.body_spoken}\n"
                f"Call to Action: {previous_draft.call_to_action}\n"
                f"Full Script: {previous_draft.full_script}\n\n"
                f"--- STRATEGIST CRITIQUE & GRADIENT ---\n"
                f"Weighted Score: {critique.weighted_score:.2f} / Threshold: {critique.approval_threshold:.1f}\n"
                f"Dimension Scores: Hook={critique.hook_tension_score:.1f}, Info={critique.info_density_score:.1f}, "
                f"Value={critique.value_delta_score:.1f}, Tech={critique.technical_precision_score:.1f}\n"
                f"Revision Instructions: {critique.revision_instructions}\n"
                f"Failing Sections:\n{failing_str}\n\n"
                "TARGETED REWRITE DIRECTIVE: Fix only the failing sections and instructions above while preserving the rest."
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
                critique=critique,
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
        domain_plugin: Optional[DomainPluginContract] = None,
        weights: Optional[EvaluationWeightsContract] = None,
    ) -> Tuple[DirectorCueSheet, DirectorStoryboardContract]:
        """Executes Role 3: Director to produce both DirectorCueSheet and validated DirectorStoryboardContract."""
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
            try:
                parsed_json = self._extract_json(raw_response)
                if "cues" in parsed_json:
                    storyboard = DirectorStoryboardContract(**parsed_json)
                    cue_sheet = _storyboard_to_cue_sheet(storyboard)
                    return cue_sheet, storyboard
                elif "scenes" in parsed_json:
                    cue_sheet = DirectorCueSheet(**parsed_json)
                    storyboard = _cue_sheet_to_storyboard(cue_sheet)
                    return cue_sheet, storyboard
            except Exception as exc:
                logger.warning(
                    "Failed to parse Director storyboard from LLM: %s. Falling back to deterministic storyboard.",
                    exc,
                )

        cue_sheet = self._generate_fallback_director(topic, writer)
        storyboard = self._generate_fallback_storyboard(topic, writer)
        return cue_sheet, storyboard

    def _generate_fallback_storyboard(
        self,
        topic: ProductionTopic,
        writer: WriterOutput,
    ) -> DirectorStoryboardContract:
        """Deterministic fallback storyboard output conforming to DirectorStoryboardContract."""
        words = topic.title.upper().split()[:4]
        overlay_text = " ".join(words) if words else "STOP SCROLLING NOW"
        opening_hook = f"Dynamic kinetic typography displaying '{overlay_text}' over terminal benchmark"

        cues = (
            DirectorVisualCueContract(
                beat_index=1,
                start_second=0.0,
                end_second=4.5,
                spoken_line=writer.hook_spoken,
                visual_type="text_overlay",
                visual_description=f"High-contrast kinetic text overlay flashing '{overlay_text}' with digital glitch riser",
                on_screen_text=overlay_text[:80],
            ),
            DirectorVisualCueContract(
                beat_index=2,
                start_second=4.5,
                end_second=36.5,
                spoken_line=writer.body_spoken,
                visual_type="terminal_output",
                visual_description="Screen recording of terminal benchmark comparison visualizing throughput speedup and latency drop",
                on_screen_text="Benchmark: 3x Throughput Speedup & 60% Lower Latency",
            ),
            DirectorVisualCueContract(
                beat_index=3,
                start_second=36.5,
                end_second=42.0,
                spoken_line=writer.call_to_action,
                visual_type="talking_head_callout",
                visual_description="Animated end-screen callout with code repository link and implementation notes discussion prompt",
                on_screen_text="Drop a comment for implementation code and benchmark reproduction",
            ),
        )

        return DirectorStoryboardContract(
            opening_visual_hook=opening_hook,
            cues=cues,
            total_duration_seconds=42.0,
        )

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
        raw_title = topic.title.strip()
        words = [w for w in raw_title.replace("—", " ").replace("-", " ").split() if w]
        short_topic = " ".join(words[:5]) if len(words) > 5 else raw_title

        return StrategistOutput(
            pain_point=f"Engineers struggle with real-world latency and cost tradeoffs in {short_topic}.",
            common_belief="Most tutorials focus on basic toy demos rather than production bottlenecks.",
            contrarian_reality="Mastering production workloads comes down to one core mental model.",
            proof_hit="Production benchmarks demonstrate 3x throughput improvement with 40% lower memory footprint.",
            target_emotion="revelation",
            hook=ThreeStepHook(
                context_lean=f"If you are building with {short_topic},",
                scroll_stop_interjection="here is the contrarian reality:",
                contrarian_snapback="Almost everyone designs their architecture completely backwards.",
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
            estimated_duration_sec=35,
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
