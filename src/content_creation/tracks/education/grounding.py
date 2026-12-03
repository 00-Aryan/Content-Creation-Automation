"""Source-grounding checks for AI Engineering scripts.

Every check here is deterministic. The independent Verifier role handles claims
that need judgment, such as overstated scope or invented causes.
"""

import logging
import re
from typing import Any, Optional

from content_creation.contracts.agency import SectionRevisionContract
from content_creation.tracks.education.models import (
    StrategistOutput,
    VerifierOutput,
    WriterOutput,
)

logger = logging.getLogger(__name__)

FACT_CHECK = "Fact check:"
NOT_FACT_CHECKED = "Not fact-checked"

_CITATION_TAG = re.compile(r"\s*\[(?:ev|evidence)_[^\]]*\]", re.IGNORECASE)
_MYTH_SIGNALS = (
    "myth",
    "misconception",
    "believe",
    "belief",
    "assume",
    "assumption",
    "people think",
    "commonly",
    "widely",
    "contrary",
    "not true",
    "wrong",
    "actually",
)
_CTA_PROMISE = re.compile(
    r"\b(checklist|breakdown|template|cheat ?sheet|notebook|pdf|guide|code|repo|github|implementation|"
    r"link|dm|pinned|download|send you|get (?:the|my)|grab (?:the|my))\b",
    re.IGNORECASE,
)
_CODE_SIGNALS = (
    "```",
    "def ",
    "import ",
    "$ ",
    ">>>",
    "terminal",
    "command line",
    "stack trace",
)
_YEAR = re.compile(r"^(?:19|20)\d\d$")


def strip_citation_tags(text: str) -> str:
    """Remove [ev_*] citation tags from text that will be spoken or shown on screen."""
    return re.sub(r"\s{2,}", " ", _CITATION_TAG.sub("", text or "")).strip()


def normalize(text: str) -> str:
    """Lowercase text and unify quotes, dashes, zero-width characters, and spacing."""
    text = (text or "").lower()
    text = re.sub(r"[​-‍﻿⁠]", "", text)
    text = text.translate(
        str.maketrans(
            {  # type: ignore[arg-type]
                "‘": "'",
                "’": "'",
                "“": '"',
                "”": '"',
                "–": "-",
                "—": "-",
                "‑": "-",
                " ": " ",
            }
        )
    )
    return re.sub(r"\s+", " ", text).strip()


def quote_in_source(quote: Optional[str], source: str) -> bool:
    """True when each part of a quote, split on ellipses, appears verbatim in the source."""
    parts = [p.strip(" .,;:\"'") for p in re.split(r"\.\.\.|…", normalize(quote or ""))]
    parts = [p for p in parts if p]
    clean_source = normalize(source)
    return bool(parts) and all(p in clean_source for p in parts)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", normalize(text))


def _has_any(text: str, terms: tuple[str, ...]) -> bool:
    clean = f" {' '.join(_words(text))} "
    return any(f" {term} " in clean for term in terms)


def validate_angle(strategist: StrategistOutput, source: str) -> StrategistOutput:
    """Reject a Strategist reply whose angle is missing or not backed by an exact source quote."""
    missing = [
        name
        for name in (
            "teachable_point",
            "angle",
            "angle_evidence",
            "viewer_question",
            "payoff",
        )
        if not getattr(strategist, name)
    ]
    if missing:
        raise ValueError(f"Missing required angle fields: {', '.join(missing)}")
    if not quote_in_source(strategist.angle_evidence, source):
        raise ValueError(
            "angle_evidence must be copied exactly from the source material"
        )
    if strategist.angle == "myth_bust" and not _has_any(
        strategist.angle_evidence or "", _MYTH_SIGNALS
    ):
        raise ValueError(
            "myth_bust needs angle_evidence where the source itself states the myth; choose another angle"
        )
    return strategist


def require_ledger(writer: WriterOutput) -> WriterOutput:
    """Reject a Writer reply without a usable claim ledger, then clean spoken text."""
    if not writer.claim_ledger:
        raise ValueError("claim_ledger must list every spoken sentence")
    missing = [
        item.sentence[:60]
        for item in writer.claim_ledger
        if item.type == "source_fact" and not (item.quote or "").strip()
    ]
    if missing:
        raise ValueError(f"source_fact sentences need an exact quote: {missing}")
    ledger = [
        item.model_copy(update={"sentence": strip_citation_tags(item.sentence)})
        for item in writer.claim_ledger
    ]
    return writer.model_copy(
        update={
            "hook_spoken": strip_citation_tags(writer.hook_spoken),
            "body_spoken": strip_citation_tags(writer.body_spoken),
            "call_to_action": strip_citation_tags(writer.call_to_action),
            "full_script": strip_citation_tags(writer.full_script),
            "claim_ledger": ledger,
        }
    )


def _issue(section: str, issue: str, fix: str) -> SectionRevisionContract:
    return SectionRevisionContract(section=section, issue=issue, concrete_fix=fix)  # type: ignore[arg-type]


def ledger_issues(writer: WriterOutput, source: str) -> list[SectionRevisionContract]:
    """Check that the claim ledger matches the script and every fact quote is real."""
    if not writer.claim_ledger:
        return []
    issues: list[SectionRevisionContract] = []
    ledger_words = [w for item in writer.claim_ledger for w in _words(item.sentence)]
    if ledger_words != _words(writer.full_script):
        issues.append(
            _issue(
                "core_insight",
                f"{FACT_CHECK} the claim list does not match the script",
                "Return one claim_ledger entry for every spoken sentence, in order, copied exactly.",
            )
        )
    for item in writer.claim_ledger:
        if item.type != "source_fact":
            continue
        # Dropped qualifiers are judged by the Verifier: a word-list check here flagged
        # hedges that belonged to other clauses of a long quote.
        if not quote_in_source(item.quote, source):
            issues.append(
                _issue(
                    "proof",
                    f'{FACT_CHECK} "{item.sentence}" cites a quote that is not in the source',
                    "Use an exact source quote, or rewrite the sentence as analogy without new facts.",
                )
            )
    return issues


def cta_issue(cta: str) -> Optional[SectionRevisionContract]:
    """Reject CTAs that promise an asset the pipeline never creates."""
    match = _CTA_PROMISE.search(cta or "")
    if not match:
        return None
    return _issue(
        "cta",
        f'CTA promises something that does not exist: "{match.group(0)}"',
        "Use a save, follow, or comment-question CTA, such as 'Save this for your next AI project.'",
    )


def verifier_issues(result: Optional[VerifierOutput]) -> list[SectionRevisionContract]:
    """Turn Verifier output into blocking issues. No result means the draft was not fact-checked."""
    if result is None:
        logger.warning("[verifier] unavailable; draft is not fact-checked")
        return [
            _issue(
                "proof",
                f"{NOT_FACT_CHECKED}: the fact checker was unavailable",
                "Generate again to run the fact check before publishing.",
            )
        ]
    return [
        _issue(
            "proof",
            f'{FACT_CHECK} "{claim.sentence}" is {claim.verdict}. {claim.reason}'.strip(),
            claim.correction
            or "Rewrite this sentence so the source directly supports it, or remove it.",
        )
        for claim in result.claims
        if claim.verdict != "supported"
    ]


def fact_issue_count(failing: Any) -> int:
    return sum(1 for f in failing if f.issue.startswith(FACT_CHECK))


def not_fact_checked(failing: Any) -> bool:
    return any(f.issue.startswith(NOT_FACT_CHECKED) for f in failing)


def sanitize_storyboard(storyboard: Any, source: str, script: str) -> Any:
    """Remove citation tags and visual types the source cannot support."""
    clean_source = normalize(source)
    has_code = any(signal in clean_source for signal in _CODE_SIGNALS)
    source_numbers = set(re.findall(r"\d+(?:\.\d+)?", clean_source))
    cues = []
    for cue in storyboard.cues:
        update: dict[str, Any] = {
            "spoken_line": strip_citation_tags(cue.spoken_line),
            "on_screen_text": strip_citation_tags(cue.on_screen_text),
        }
        cue_text = (
            f"{cue.on_screen_text or ''} {cue.visual_description} {cue.spoken_line}"
        )
        # A year is a date, not a measurement, so it cannot justify a chart.
        cue_numbers = {
            n for n in re.findall(r"\d+(?:\.\d+)?", cue_text) if not _YEAR.match(n)
        }
        if cue.visual_type == "benchmark_chart" and not (cue_numbers & source_numbers):
            update["visual_type"] = "diagram"
        if (
            cue.visual_type in ("code_diff", "terminal_output")
            and not has_code
            and "illustrative" not in cue.visual_description.lower()
        ):
            update["visual_type"] = "diagram"
        cues.append(cue.model_copy(update=update))
    spoken = [w for cue in cues for w in _words(cue.spoken_line)]
    if spoken and spoken != _words(script):
        logger.info("[director] cue spoken lines differ from the final script")
    return storyboard.model_copy(update={"cues": tuple(cues)})


def overlay_is_grounded(overlay: str, script: str) -> bool:
    """An opening overlay may only reuse words from the script, so it cannot add a claim."""
    script_words = set(_words(script))
    return all(word in script_words for word in _words(overlay) if len(word) > 3)
