"""Mock model replies that follow the AI Engineering grounding contract."""

import json
import re
from typing import Any


def strategist_payload(quote: str) -> dict[str, Any]:
    """New-format Strategist fields, plus the legacy fields some tests still read."""
    return {
        "teachable_point": "Reuse identical prompt prefixes.",
        "angle": "surprising_fact",
        "angle_evidence": quote,
        "viewer_question": "Why is your app doing repeat work?",
        "payoff": "Identical prefixes can be reused.",
        "proof_hit": quote,
        "target_emotion": "clarity",
        "must_not_claim": [],
        "pain_point": "Slow apps",
        "hook": {
            "context_lean": "Your app is slow.",
            "scroll_stop_interjection": "Stop.",
            "contrarian_snapback": "Reuse it.",
        },
    }


def strategist_reply(quote: str) -> str:
    return json.dumps(strategist_payload(quote))


def sentences(script: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", script.strip()) if s]


def ledger(script: str) -> list[dict[str, Any]]:
    """Mark every sentence editorial. Real Writers mark facts as source_fact with a quote."""
    return [
        {"sentence": s, "type": "editorial", "quote": None} for s in sentences(script)
    ]


def with_ledger(writer_json: str) -> str:
    data = json.loads(writer_json)
    data["claim_ledger"] = ledger(data["full_script"])
    return json.dumps(data)


def verifier_reply(script: str, flagged: tuple[str, ...] = ()) -> str:
    return json.dumps(
        {
            "claims": [
                {
                    "sentence": s,
                    "verdict": "unsupported" if s in flagged else "supported",
                    "reason": "Not in source" if s in flagged else "",
                    "correction": "",
                }
                for s in sentences(script)
            ]
        }
    )
