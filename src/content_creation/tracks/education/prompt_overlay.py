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

from content_creation.contracts.evidence import EvidenceBundleContract

logger = logging.getLogger(__name__)

DEFAULT_STYLE_GUIDE_PATH = Path("docs") / "voice-and-style.md"


def load_voice_and_style_guide(custom_path: Optional[Union[Path, str]] = None) -> Optional[str]:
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
) -> str:
    """Compose a multi-layered prompt cleanly without mutating the base template.

    Layers:
    1. Base Role Prompt.
    2. Voice and Style Guide constraints (docs/voice-and-style.md).
    3. Source Evidence Context & citation rules ([evidence_id]).
    4. Operator Instruction Overlay (highest runtime priority).

    Args:
        base_prompt: The base prompt string for the role.
        voice_style_path: Optional path to voice-and-style.md.
        evidence_bundle: Optional EvidenceBundleContract containing ground-truth items.
        operator_instruction: Optional operator guidance or override.
        role: Optional role name for role-specific framing.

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

    # Layer 3: Evidence Bundle & Citation Mandate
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

    # Layer 4: Operator Instruction Overlay
    if operator_instruction and operator_instruction.strip():
        sections.append(
            "\n\n--- LAYER: OPERATOR INSTRUCTION OVERLAY ---\n"
            "CRITICAL PRIORITY OVERRIDE:\n"
            f"The human operator provided this explicit directive for this run:\n"
            f"\"{operator_instruction.strip()}\"\n"
            "You MUST incorporate this direction into your output while adhering to factual accuracy."
        )

    return "\n".join(sections)
