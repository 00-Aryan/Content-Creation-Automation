"""Composable Overlay Prompt Architecture for Stage 3 Education Track Synthesis.

Assembles role prompts modularly from decoupled layers:
1. Base Role Template (Strategist / Writer / Director).
2. Voice & Style Guide (docs/voice-and-style.md).
3. Evidence Bundle Citation Context ([evidence_id] citations).
4. Operator Instruction Overlay (runtime overrides e.g. 'make the hook contrarian').
"""

import logging
import os
from pathlib import Path
from typing import Optional, Union

from content_creation.contracts.agency import (
    DomainPluginContract,
    EvaluationWeightsContract,
    GamingInputsContract,
    StrategistCritiqueContract,
)
from content_creation.contracts.evidence import EvidenceBundleContract
from content_creation.tracks.education.teachability import most_relevant

logger = logging.getLogger(__name__)

DEFAULT_STYLE_GUIDE_PATH = Path("docs") / "voice-and-style.md"


def load_voice_and_style_guide(
    custom_path: Optional[Union[Path, str]] = None,
) -> Optional[str]:
    """Load the voice and style guide from disk with explicit UTF-8 encoding.

    Args:
        custom_path: Optional explicit path to voice-and-style.md.

    Returns:
        String content if found and readable, None otherwise.
    """
    path = Path(custom_path) if custom_path else DEFAULT_STYLE_GUIDE_PATH
    if not path.is_absolute():
        repo_root = os.environ.get("CONTENT_FACTORY_ROOT")
        if repo_root:
            cand = Path(repo_root) / path
            if cand.exists():
                path = cand

    if not path.exists():
        logger.debug("Voice and style guide not found at %s.", path)
        return None

    try:
        return path.read_text(encoding="utf-8")
    except Exception as ex:
        logger.warning("Failed to read voice and style guide from %s: %s", path, ex)
        return None


def compose_overlay_prompt(
    base_prompt: str,
    voice_style_path: Optional[Union[Path, str]] = None,
    evidence_bundle: Optional[EvidenceBundleContract] = None,
    operator_instruction: Optional[str] = None,
    role: Optional[str] = None,
    domain_plugin: Optional[DomainPluginContract] = None,
    weights: Optional[EvaluationWeightsContract] = None,
    critique: Optional[StrategistCritiqueContract] = None,
    gaming_inputs: Optional[GamingInputsContract] = None,
    focus_text: Optional[str] = None,
) -> str:
    """Compose a multi-layered prompt cleanly without mutating the base template.

    focus_text, when given, keeps only the persona and pain point most related to the topic,
    so generic audience pain points do not leak into an unrelated script.

    Layers:
    1. Base Role Prompt.
    2. Voice and Style Guide constraints (docs/voice-and-style.md).
    3. Domain Plugin Profile (personas, pain points, banned patterns, role rules, and active weights).
    4. Source Evidence Context & citation rules ([evidence_id]).
    5. Operator Instruction Overlay (highest runtime priority).
    6. Gaming Context & Ground Truth (when gaming_inputs is provided).
    7. Quantitative Strategist Critique & Revision Gradient.

    Args:
        base_prompt: The base prompt string for the role.
        voice_style_path: Optional path to voice-and-style.md.
        evidence_bundle: Optional EvidenceBundleContract containing ground-truth items.
        operator_instruction: Optional operator guidance or override.
        role: Optional role name for role-specific framing ('strategist', 'writer', 'director').
        domain_plugin: Optional DomainPluginContract defining niche profiles and rules.
        weights: Optional EvaluationWeightsContract for strategist scoring sliders.
        critique: Optional StrategistCritiqueContract for quantitative feedback.
        gaming_inputs: Optional GamingInputsContract for domain-specific grounding.

    Returns:
        Structured composable prompt string ready for LLM synthesis.
    """
    sections = [base_prompt.strip()]

    # Layer 2: Voice & Style Guide
    style_guide = load_voice_and_style_guide(voice_style_path)
    if style_guide:
        sections.append(
            "\n\n--- LAYER: VOICE & STYLE GUIDE ---\n"
            "Apply the following tone, relatability, and storytelling constraints:\n"
            f"{style_guide.strip()}"
        )

    # Layer 3: Domain Plugin Profile
    if domain_plugin:
        plugin_lines = [
            f"\n\n--- LAYER: DOMAIN PLUGIN PROFILE ({domain_plugin.domain_name}) ---",
            f"Domain ID: {domain_plugin.plugin_id}",
        ]

        personas = list(domain_plugin.target_personas)
        pains = list(domain_plugin.audience_pain_points)
        if focus_text:
            personas = [p for p in [most_relevant(personas, focus_text)] if p]
            pains = [p for p in [most_relevant(pains, focus_text)] if p]

        if personas:
            plugin_lines.append("\nTARGET AUDIENCE PERSONAS:")
            for persona in personas:
                plugin_lines.append(f"- {persona}")

        if pains:
            plugin_lines.append("\nAUDIENCE PAIN POINTS:")
            for pain in pains:
                plugin_lines.append(f"- {pain}")

        if domain_plugin.banned_patterns:
            plugin_lines.append(
                "\nBANNED PATTERNS & SLOP PHRASES (STRICTLY FORBIDDEN):"
            )
            for banned in domain_plugin.banned_patterns:
                plugin_lines.append(f'- "{banned}"')

        clean_role = (role or "").lower().strip()
        overlays = domain_plugin.role_overlays
        if clean_role == "writer" and overlays.writer_rules:
            plugin_lines.append("\nROLE RULES (WRITER):")
            for rule in overlays.writer_rules:
                plugin_lines.append(f"- {rule}")
        elif clean_role == "strategist" and overlays.strategist_rules:
            plugin_lines.append("\nROLE RULES (STRATEGIST):")
            for rule in overlays.strategist_rules:
                plugin_lines.append(f"- {rule}")
        elif clean_role == "director" and overlays.director_rules:
            plugin_lines.append("\nROLE RULES (DIRECTOR):")
            for rule in overlays.director_rules:
                plugin_lines.append(f"- {rule}")
        elif not clean_role:
            if overlays.writer_rules:
                plugin_lines.append("\nROLE RULES (WRITER):")
                for rule in overlays.writer_rules:
                    plugin_lines.append(f"- {rule}")
            if overlays.strategist_rules:
                plugin_lines.append("\nROLE RULES (STRATEGIST):")
                for rule in overlays.strategist_rules:
                    plugin_lines.append(f"- {rule}")
            if overlays.director_rules:
                plugin_lines.append("\nROLE RULES (DIRECTOR):")
                for rule in overlays.director_rules:
                    plugin_lines.append(f"- {rule}")

        # Active evaluation weights injection for Strategist
        if clean_role == "strategist" or weights is not None:
            active_weights = (
                weights if weights is not None else domain_plugin.default_weights
            ).normalized()
            plugin_lines.append(
                "\nACTIVE EVALUATION WEIGHTAGE SLIDERS (Grading Rubric summing to 1.0):\n"
                f"- Hook Tension (Curiosity / Scroll-Stop Contrarian Premise): {active_weights.hook_tension:.2f}\n"
                f"- Info Density (Save-worthy actionable frameworks, zero fluff): {active_weights.info_density:.2f}\n"
                f"- Value Delta (Before-vs-After / 'What I was doing wrong'): {active_weights.value_delta:.2f}\n"
                f"- Technical Precision (Accurate mechanics and terminology): {active_weights.technical_precision:.2f}\n"
                f"Approval Threshold: {domain_plugin.approval_threshold:.1f} / 10.0"
            )

        sections.append("\n".join(plugin_lines))
    elif weights is not None and (role or "").lower().strip() == "strategist":
        active_weights = weights.normalized()
        sections.append(
            "\n\n--- LAYER: EVALUATION WEIGHTAGE SLIDERS ---\n"
            "ACTIVE EVALUATION WEIGHTAGE SLIDERS (Grading Rubric summing to 1.0):\n"
            f"- Hook Tension (Curiosity / Scroll-Stop Contrarian Premise): {active_weights.hook_tension:.2f}\n"
            f"- Info Density (Save-worthy actionable frameworks, zero fluff): {active_weights.info_density:.2f}\n"
            f"- Value Delta (Before-vs-After / 'What I was doing wrong'): {active_weights.value_delta:.2f}\n"
            f"- Technical Precision (Accurate mechanics and terminology): {active_weights.technical_precision:.2f}"
        )

    # Layer 4: Evidence Bundle & Citation Mandate
    if evidence_bundle and evidence_bundle.items:
        citation_context = evidence_bundle.to_citation_context()
        sections.append(
            "\n\n--- LAYER: GROUND-TRUTH EVIDENCE & CITATIONS ---\n"
            "The following verified evidence items are provided from Stage 1.5 research:\n"
            f"{citation_context}\n\n"
            "MANDATORY CITATION RULE:\n"
            "When asserting factual findings, benchmarks, or specific technical mechanisms, "
            "you MUST cite the corresponding [evidence_id] tag (e.g. [ev_art_1]). "
            "Never invent or hallucinate evidence tags not listed in the verified items above."
        )

    # Layer 5: Operator Instruction Overlay
    if operator_instruction and operator_instruction.strip():
        sections.append(
            "\n\n--- LAYER: OPERATOR INSTRUCTION OVERLAY ---\n"
            "CRITICAL PRIORITY OVERRIDE:\n"
            f"The human operator provided this explicit directive for this run:\n"
            f'"{operator_instruction.strip()}"\n'
            "You MUST incorporate this direction into your output while adhering to factual accuracy."
        )

    # Layer: Gaming Context Block (when gaming_inputs is provided)
    if gaming_inputs is not None:
        submode_arcs = {
            "patch_notes": "Stat Shock -> Winners/Losers -> Rank Impact",
            "meta_shift": "Old Meta -> Trigger -> New Counter",
            "clutch_breakdown": "Freeze Mid-Clutch -> Hidden Micro-Decision -> Frame-by-Frame Payoff",
        }
        beat_arc = submode_arcs.get(gaming_inputs.submode, gaming_inputs.submode)
        gaming_lines = [
            "\n\n--- LAYER: GAMING CONTEXT & GROUND TRUTH ---",
            f"Game Title: {gaming_inputs.game_title}",
            f"Active Submode: {gaming_inputs.submode} (Required Beat Arc: {beat_arc})",
            f"Target Rank Tier: {gaming_inputs.target_rank_tier}",
        ]
        if gaming_inputs.patch_version:
            gaming_lines.append(f"Patch Version: {gaming_inputs.patch_version}")
        if gaming_inputs.clip_source_timestamp:
            gaming_lines.append(
                f"VOD / Clip Timestamp Window: {gaming_inputs.clip_source_timestamp}"
            )
        if gaming_inputs.hot_take_angle:
            gaming_lines.append(f"Hot Take Angle: {gaming_inputs.hot_take_angle}")
        gaming_lines.append(
            f"\nVERIFIED SOURCE MATERIAL (Ground Truth):\n{gaming_inputs.source_material.strip()}"
        )
        sections.append("\n".join(gaming_lines))

    # Layer 6: Quantitative Strategist Critique & Revision Gradient
    if critique is not None:
        critique_lines = [
            "\n\n--- LAYER: QUANTITATIVE STRATEGIST CRITIQUE & REVISION GRADIENT ---",
            f"The previous draft scored {critique.weighted_score:.2f} / 10.0 against approval threshold {critique.approval_threshold:.1f} (Approved: {critique.approved}).",
            "Dimension Scores (Graded by Content Strategist):",
            f"- Hook Tension: {critique.hook_tension_score:.1f}/10",
            f"- Info Density: {critique.info_density_score:.1f}/10",
            f"- Value Delta: {critique.value_delta_score:.1f}/10",
            f"- Technical Precision: {critique.technical_precision_score:.1f}/10",
        ]
        if critique.revision_instructions:
            critique_lines.append(
                f"\nTop-Level Revision Instructions:\n{critique.revision_instructions}"
            )
        if critique.failing_sections:
            critique_lines.append("\nFailing Sections to Fix:")
            for item in critique.failing_sections:
                critique_lines.append(
                    f"- [{item.section.upper()}] Issue: {item.issue} -> Fix: {item.concrete_fix}"
                )
        critique_lines.append(
            "\nREVISION MANDATE:\n"
            "Target your revisions strictly to address the failing sections and low-scoring dimensions above. "
            "Do NOT blindly rewrite sections that are already working."
        )
        sections.append("\n".join(critique_lines))

    return "\n".join(sections)
