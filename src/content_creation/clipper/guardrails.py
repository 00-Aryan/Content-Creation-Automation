"""Overlay Numeric Guardrail for Clipper Foundation.

Verifies on-screen overlay text numeric claims and unit deltas against source transcript
evidence to prevent hallucinated numbers or ungrounded claims.
"""

import re
from typing import Sequence

from content_creation.contracts.clipper import ClipCutRangeContract
from content_creation.contracts.video_rag import OverlayGuardrailReport

UNIT_SYNONYMS = {
    "s": "s",
    "sec": "s",
    "secs": "s",
    "second": "s",
    "seconds": "s",
    "cd": "cd",
    "cooldown": "cd",
    "cooldowns": "cd",
    "dmg": "dmg",
    "damage": "dmg",
    "ms": "ms",
    "millisecond": "ms",
    "milliseconds": "ms",
    "m": "min",
    "min": "min",
    "mins": "min",
    "minute": "min",
    "minutes": "min",
    "%": "pct",
    "percent": "pct",
    "pct": "pct",
    "x": "x",
    "times": "x",
}

NUMERIC_TOKEN_RE = re.compile(
    r"(\b\d+(?:\.\d+)?)\s*([a-zA-Z%]+(?:\s+[a-zA-Z]+)?)?", re.IGNORECASE
)


def _extract_numeric_entities(
    text: str,
) -> list[tuple[float, tuple[str, ...], str]]:
    """Extract list of (numeric_val, canonical_units_tuple, raw_token_str)."""
    entities: list[tuple[float, tuple[str, ...], str]] = []
    if not text:
        return entities

    for match in NUMERIC_TOKEN_RE.finditer(text):
        num_str = match.group(1)
        try:
            num_val = float(num_str)
        except ValueError:
            continue

        raw_unit = match.group(2) or ""
        # Break unit string into words
        unit_words = re.findall(r"[a-zA-Z%]+", raw_unit.lower())
        canonical_units: set[str] = set()
        matched_unit_words: list[str] = []

        for w in unit_words:
            if w in UNIT_SYNONYMS:
                canonical_units.add(UNIT_SYNONYMS[w])
                matched_unit_words.append(w)

        if matched_unit_words:
            raw_token = f"{num_str}{' ' if match.group(0)[len(num_str):].startswith(' ') else ''}{' '.join(matched_unit_words)}"
        else:
            raw_token = num_str

        entities.append((num_val, tuple(sorted(canonical_units)), raw_token.strip()))

    return entities


def verify_overlay_numbers(
    cuts: Sequence[ClipCutRangeContract], source_transcript: str
) -> OverlayGuardrailReport:
    """Audit overlay text across cuts, validating numbers against the source transcript."""
    transcript_entities = _extract_numeric_entities(source_transcript)
    unverified: list[str] = []

    for cut in cuts:
        if not cut.overlay_text:
            continue

        overlay_entities = _extract_numeric_entities(cut.overlay_text)
        for num_val, units, raw_token in overlay_entities:
            verified = False

            for t_num, t_units, _ in transcript_entities:
                if abs(num_val - t_num) < 1e-4:
                    if not units:
                        # Bare number matches
                        verified = True
                        break
                    elif not t_units:
                        # Number matches even if transcript omitted unit word
                        verified = True
                        break
                    elif set(units).issubset(set(t_units)) or set(t_units).issubset(
                        set(units)
                    ):
                        # Matching unit family (e.g. s/cd matching second/cooldown)
                        verified = True
                        break

            if not verified and raw_token not in unverified:
                unverified.append(raw_token)

    passed = len(unverified) == 0
    return OverlayGuardrailReport(
        numeric_delta_verified=passed,
        unverified_numbers=tuple(unverified),
        passed=passed,
    )
