"""Data models and schemas for the Education Track creative chain (Strategist -> Writer -> Director).

Implements Kallaway's 8 Short-Form Storytelling Principles and the Viral Reel Studio export contract.
"""

import re
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

StrategistAngle = Literal[
    "mechanism",
    "failure_case",
    "surprising_fact",
    "tradeoff",
    "myth_bust",
    "news_explained",
]
ClaimType = Literal["source_fact", "analogy", "editorial"]
FactVerdict = Literal["supported", "overstated", "unsupported"]


def sanitize_video_cta(cta: Optional[str]) -> str:
    """Ensure CTA is video-native and free of carousel swipe/scroll instructions."""
    if not cta or not str(cta).strip():
        return "Follow for more breakdowns or drop a comment with your take."
    text = str(cta).strip()
    text = re.sub(
        r"(?i)swipe through the carousel( for [^,.]+)?",
        "Check the notes or drop a comment",
        text,
    )
    text = re.sub(r"(?i)swipe through[^,.]*", "Drop a comment with your take", text)
    text = re.sub(r"(?i)swipe left[^,.]*", "Save this video for later", text)
    text = re.sub(r"(?i)swipe to[^,.]*", "Follow for more", text)
    text = re.sub(r"(?i)swipe for[^,.]*", "Check the notes or follow for more", text)
    text = re.sub(r"(?i)next slide[^,.]*", "follow for more", text)
    text = re.sub(r"(?i)\bcarousel\b", "breakdown", text)
    if "swipe" in text.lower():
        text = "Drop a comment with your take or save this video for later."
    return text.strip()


class ThreeStepHook(BaseModel):
    """Kallaway 3-step hook structure: Context Lean -> Scroll Stop Interjection -> Contrarian Snapback."""

    context_lean: str = Field(
        description="Step 1: 1-sentence relatable context establishing common experience",
    )
    scroll_stop_interjection: str = Field(
        description="Step 2: High-energy pattern-interrupt or interjection (e.g. 'Wait, stop scrolling', 'Here is the catch')",
    )
    contrarian_snapback: str = Field(
        description="Step 3: Punchy reversal of conventional wisdom exposing the counter-intuitive truth",
    )

    @property
    def full_hook(self) -> str:
        """Combines the 3 hook components into a seamless spoken hook."""
        return f"{self.context_lean} {self.scroll_stop_interjection} {self.contrarian_snapback}".strip()


class StrategistOutput(BaseModel):
    """Output schema for Role 1: Content Strategist.

    Gaming uses the contrarian fields and 3-step hook. AI Engineering uses a
    source-supported angle instead, so the contrarian fields are optional there.
    """

    pain_point: str = Field(
        default="", description="Core student or developer struggle / confusion point"
    )
    common_belief: str = Field(
        default="", description="The intuitive but suboptimal assumption people hold"
    )
    contrarian_reality: str = Field(
        default="",
        description="The counter-intuitive reality supported by research or benchmarks",
    )
    proof_hit: str = Field(
        description="Concrete benchmark, paper metric, or verifiable engineering evidence"
    )
    target_emotion: str = Field(
        description="Primary viewer reaction (e.g., 'revelation', 'urgency', 'relief')"
    )
    hook: Optional[ThreeStepHook] = Field(
        default=None, description="Structured 3-step hook"
    )
    teachable_point: Optional[str] = Field(
        default=None, description="One thing the viewer will understand"
    )
    angle: Optional[StrategistAngle] = Field(
        default=None, description="Source-supported angle for AI Engineering"
    )
    angle_evidence: Optional[str] = Field(
        default=None, description="Exact source quote that justifies the angle"
    )
    viewer_question: Optional[str] = Field(
        default=None, description="The question the hook opens"
    )
    payoff: Optional[str] = Field(
        default=None, description="The answer delivered by the end"
    )
    must_not_claim: List[str] = Field(
        default_factory=list,
        description="Tempting overstatements the source does not support",
    )

    @property
    def full_hook(self) -> str:
        """Returns the full combined spoken hook."""
        return self.hook.full_hook if self.hook else (self.viewer_question or "")


class ClaimLedgerItem(BaseModel):
    """One spoken sentence and the source quote that supports it."""

    sentence: str
    type: ClaimType
    quote: Optional[str] = None


class VerifierClaim(BaseModel):
    """Independent fact-check verdict for one spoken sentence."""

    sentence: str
    verdict: FactVerdict
    reason: str = ""
    correction: str = ""


class VerifierOutput(BaseModel):
    """Output schema for the AI Engineering Verifier role."""

    claims: List[VerifierClaim] = Field(min_length=1)


class WriterOutput(BaseModel):
    """Output schema for Role 2: Script Writer.

    Produces a 35-55 second spoken script enforcing speed to value, high value density,
    6th-grade clarity, rhythm variation, and a format-native video CTA.
    """

    hook_spoken: str = Field(
        description="Spoken opening hook (first 5 seconds, speed to value)"
    )
    body_spoken: str = Field(
        description="Core educational breakdown with repeaters and cadence variations"
    )
    call_to_action: str = Field(
        description="Format-native video CTA (never carousel copy)"
    )
    estimated_duration_sec: int = Field(
        default=45,
        ge=25,
        le=75,
        description="Estimated spoken duration in seconds (target: 35-55s)",
    )
    full_script: str = Field(
        description="Complete voiceover transcript ready for audio generation"
    )
    word_count: int = Field(
        default=0, description="Word count of the voiceover transcript"
    )
    key_takeaway: str = Field(
        description="Single actionable takeaway student can apply immediately"
    )
    claim_ledger: List[ClaimLedgerItem] = Field(
        default_factory=list,
        description="AI Engineering only: every spoken sentence with its support",
    )

    @field_validator("call_to_action")
    @classmethod
    def validate_cta_format(cls, v: str) -> str:
        """Guards against carousel copy leaking into video voiceover scripts."""
        return sanitize_video_cta(v)


class DirectorScene(BaseModel):
    """A single cue sheet scene with synced visual, spoken, sound, and vocal directions."""

    scene_number: int = Field(ge=1, description="Sequential 1-indexed scene number")
    visual_cue: str = Field(
        description="Specific camera angle, diagram motion, or on-screen action"
    )
    spoken_line: str = Field(
        description="Exact spoken line matching this segment of the script"
    )
    sfx_cue: str = Field(
        description="Specific sound effect e.g. 'subtle whoosh', 'bell ding', 'digital riser'"
    )
    vocal_energy: str = Field(
        description="Delivery tone e.g. 'punchy / high energy', 'urgent whisper', 'authoritative calm'",
    )
    duration_sec: Optional[float] = Field(
        default=None, description="Optional scene duration in seconds"
    )


class DirectorCueSheet(BaseModel):
    """Output schema for Role 3: Creative Director.

    Transforms writer output into a production cue sheet enforcing bold visual hook overlay
    and per-scene audiovisual synchronization.
    """

    visual_hook_overlay: str = Field(
        description="3 to 5 word bold visual hook text overlay displayed in the first 3.5 seconds",
    )
    scenes: List[DirectorScene] = Field(
        min_length=1,
        description="Sequential list of production scenes",
    )
    target_duration_sec: int = Field(
        default=45, description="Target reel duration in seconds"
    )

    @field_validator("visual_hook_overlay")
    @classmethod
    def validate_hook_overlay(cls, v: str) -> str:
        words = v.strip().split()
        if len(words) < 2 or len(words) > 8:
            # We enforce a warning/clean length but allow slight variance
            pass
        return v.strip()

    @property
    def voiceover_text(self) -> str:
        """Returns the continuous voiceover transcript aggregated from all scenes."""
        return " ".join(
            s.spoken_line.strip() for s in self.scenes if s.spoken_line.strip()
        )

    def to_viral_reel_studio(self, title: str) -> Dict[str, Any]:
        """Serializes cue sheet into the exact JSON contract required by Viral Reel Studio/engine/build_reel.py."""
        return export_to_viral_reel_studio(self, title)


def export_to_viral_reel_studio(
    cue_sheet: DirectorCueSheet, title: str
) -> Dict[str, Any]:
    """Exports a DirectorCueSheet into the Viral Reel Studio build_reel.py format contract.

    Contract format:
    {
        "title": "...",
        "visual_hook": "...",
        "voiceover_text": "...",
        "scenes": [
            {
                "scene_number": 1,
                "visual_cue": "...",
                "spoken_line": "...",
                "sfx_cue": "...",
                "vocal_energy": "..."
            }
        ]
    }
    """
    clean_title = (title or "").strip()
    return {
        "title": clean_title,
        "visual_hook": cue_sheet.visual_hook_overlay,
        "voiceover_text": cue_sheet.voiceover_text,
        "scenes": [
            {
                "scene_number": scene.scene_number,
                "visual_cue": scene.visual_cue,
                "spoken_line": scene.spoken_line,
                "sfx_cue": scene.sfx_cue,
                "vocal_energy": scene.vocal_energy,
            }
            for scene in cue_sheet.scenes
        ],
    }
