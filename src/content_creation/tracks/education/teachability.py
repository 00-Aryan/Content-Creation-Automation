"""Deterministic topic checks for the AI Engineering track: teachability, format, and focus.

These run before any model call, so they cost nothing and behave the same every time.
"""

import re
from typing import Optional, Sequence, Tuple

READY, WEAK, BLOCKED = "ready", "weak", "blocked"

_ANNOUNCEMENT = re.compile(
    r"\b(appoints?|appointed|joins|hires?|hired|partners? with|partnering|partnership|to acquire|acquires|"
    r"acquisition|welcomes|names .* as|chief .* officer|funding round|raises \$|fellowship|fellows|conference|"
    r"registration|breaks ground|community|journalism|grant program)\b",
    re.IGNORECASE,
)
_TEACHABLE = re.compile(
    r"(\b\d+(?:\.\d+)?\s?(?:x|%|ms|gb|tb|hours?|weeks?|days?|minutes?)\b|"
    r"\b(how|why|works?|architecture|pipeline|mechanism|algorithms?|fail(?:ed|ure|s)?|outage|bug|incident|attack|"
    r"breach|malware|hoax|fake|banned|misuse|trade-?offs?|versus|vs\.?|latency|benchmark|accuracy|training|"
    r"inference|models?|agents?|agentic|retrieval|evaluat\w*|security|search|scan\w*|reduced?|faster|cost|"
    r"code|coding|programming|language|gpu|open-source|robotics|reasoning)\b)",
    re.IGNORECASE,
)

# Keyword cues for each content format in config/domain_plugins/ai_engineering.yaml.
_FORMAT_CUES = {
    "production_postmortem": (
        "outage",
        "incident",
        "failure",
        "failed",
        "bug",
        "breach",
        "attack",
        "hoax",
        "banned",
        "misuse",
        "threat",
        "fake",
        "broke",
    ),
    "system_design": (
        "architecture",
        "pipeline",
        "latency",
        "scaling",
        "infrastructure",
        "serving",
        "runtime",
        "container",
        "throughput",
        "cache",
        "caching",
        "retrieval",
    ),
    "interview_question": (
        "interview",
        "tradeoff",
        "trade-off",
        "versus",
        "difference between",
        "explain",
    ),
    "roadmap": ("roadmap", "learn", "career", "beginner", "path", "skills", "course"),
    "tech_stack_deep_dive": (
        "model",
        "api",
        "framework",
        "library",
        "tool",
        "release",
        "codex",
        "sdk",
        "research",
    ),
}


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def assess_topic(
    title: str, excerpt: Optional[str], url: Optional[str]
) -> Tuple[str, str]:
    """Rate whether a topic can become a grounded teaching video, with a short reason."""
    text = (excerpt or "").strip()
    has_text = bool(text) and text.lower() != "unknown"
    if not has_text and not url:
        return BLOCKED, "No source text or link. Write your own topic with notes."
    combined = f"{title} {text}"
    if _ANNOUNCEMENT.search(combined):
        return WEAK, "Looks like a business announcement, not a technical lesson."
    if not has_text:
        return WEAK, "No summary yet. The source will be fetched when you generate."
    if len(text.split()) < 12:
        return WEAK, "The summary is very short, so the script may be thin."
    if not _TEACHABLE.search(combined):
        return WEAK, "No clear mechanism, failure, or tradeoff to teach."
    return READY, "Has a concrete mechanism, failure, or result to explain."


def route_format(title: str, source: str, formats: Sequence[str]) -> Tuple[str, str]:
    """Pick the plugin content format whose cues best match the topic, with a one-line reason."""
    text = f"{title} {source[:3000]}".lower()
    best, best_hits = "", 0
    for fmt in formats:
        hits = [cue for cue in _FORMAT_CUES.get(fmt, ()) if cue in text]
        if len(hits) > best_hits:
            best, best_hits = fmt, len(hits)
            reason = f"matched {', '.join(hits[:3])}"
    if not best:
        fallback = (
            "tech_stack_deep_dive" if "tech_stack_deep_dive" in formats else formats[0]
        )
        return fallback, "no strong format cue, so explain the core idea"
    return best, reason


def most_relevant(options: Sequence[str], focus_text: str) -> Optional[str]:
    """Return the option sharing the most words with the topic, or the first option on a tie."""
    if not options:
        return None
    focus = _words(focus_text)
    return max(options, key=lambda option: len(_words(option) & focus))
