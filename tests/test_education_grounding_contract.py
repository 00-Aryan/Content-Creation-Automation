"""Batch 2: source-backed angle, claim ledger, Verifier gate, Director and CTA rules."""

import json

import pytest

from content_creation.contracts.agency import DirectorStoryboardContract
from content_creation.tracks.base import ProductionTopic
from content_creation.tracks.education.domain_plugins import DomainPluginRegistry
from content_creation.tracks.education.grounding import (
    cta_issue,
    ledger_issues,
    overlay_is_grounded,
    require_ledger,
    sanitize_storyboard,
    strip_citation_tags,
    validate_angle,
    verifier_issues,
)
from content_creation.tracks.education.models import (
    StrategistOutput,
    VerifierOutput,
    WriterOutput,
)
from content_creation.tracks.education.plugin import EducationTrackPlugin
from tests.education_replies import (
    sentences,
    strategist_payload,
    strategist_reply,
    verifier_reply,
)

SOURCE = (
    "The approach can reduce the initial search for candidate molecules from years to hours. "
    "This activity likely originated in the United States. "
    "One threat actor researched how to use LLMs to automate penetration testing by analyzing Nmap scan output."
)


def _writer(script: str, ledger: list[dict]) -> WriterOutput:
    return WriterOutput(
        hook_spoken="Hook.",
        body_spoken=script,
        call_to_action="Save this.",
        full_script=script,
        key_takeaway="Takeaway.",
        claim_ledger=ledger,
    )


# Stage 4: Strategist angle


def test_valid_angle_passes():
    output = StrategistOutput(
        **strategist_payload("reduce the initial search for candidate molecules")
    )
    assert validate_angle(output, SOURCE).angle == "surprising_fact"


def test_fake_angle_quote_is_rejected():
    output = StrategistOutput(
        **strategist_payload("compress antibiotic discovery into hours")
    )
    with pytest.raises(ValueError, match="copied exactly"):
        validate_angle(output, SOURCE)


def test_myth_bust_needs_a_myth_in_the_source():
    payload = {**strategist_payload("reduce the initial search"), "angle": "myth_bust"}
    with pytest.raises(ValueError, match="myth_bust"):
        validate_angle(StrategistOutput(**payload), SOURCE)


def test_old_and_gaming_strategist_payloads_still_load():
    legacy = {
        "pain_point": "P",
        "common_belief": "B",
        "contrarian_reality": "R",
        "proof_hit": "H",
        "target_emotion": "revelation",
        "hook": {
            "context_lean": "L",
            "scroll_stop_interjection": "I",
            "contrarian_snapback": "S",
        },
    }
    output = StrategistOutput(**legacy)
    assert output.common_belief == "B" and output.full_hook == "L I S"
    with pytest.raises(ValueError, match="Missing required angle fields"):
        validate_angle(output, SOURCE)


# Stage 5: Writer claim ledger


def test_writer_without_ledger_or_quote_is_rejected():
    with pytest.raises(ValueError, match="claim_ledger"):
        require_ledger(_writer("One line.", []))
    with pytest.raises(ValueError, match="exact quote"):
        require_ledger(
            _writer(
                "One line.",
                [{"sentence": "One line.", "type": "source_fact", "quote": None}],
            )
        )


def test_citation_tags_are_removed_from_speech():
    writer = require_ledger(
        _writer(
            "Search got faster [ev_art_1].",
            [{"sentence": "Search got faster [ev_art_1].", "type": "editorial"}],
        )
    )
    assert writer.full_script == "Search got faster."
    assert strip_citation_tags("Fact [ev_base_2] here.") == "Fact here."


def test_fake_quote_and_mismatch_are_flagged():
    script = "Discovery went from years to hours. It came from the United States."
    # A long quote with a hedge in another clause must not be flagged; the Verifier judges qualifiers.
    long_quote = [
        {
            "sentence": "It came from the United States.",
            "type": "source_fact",
            "quote": "likely originated in the United States",
        },
        {"sentence": "Discovery went from years to hours.", "type": "editorial"},
    ]
    assert (
        ledger_issues(
            _writer(
                "It came from the United States. Discovery went from years to hours.",
                long_quote,
            ),
            SOURCE,
        )
        == []
    )

    fake = [
        {
            "sentence": script,
            "type": "source_fact",
            "quote": "OpenAI spotted the tell in seconds",
        }
    ]
    assert any(
        "not in the source" in i.issue
        for i in ledger_issues(_writer(script, fake), SOURCE)
    )

    partial = [{"sentence": "Discovery went from years to hours.", "type": "editorial"}]
    assert any(
        "does not match the script" in i.issue
        for i in ledger_issues(_writer(script, partial), SOURCE)
    )


def test_faithful_ledger_passes():
    script = "The initial search can drop from years to hours."
    ledger = [
        {
            "sentence": script,
            "type": "source_fact",
            "quote": "can reduce the initial search for candidate molecules from years to hours",
        }
    ]
    assert ledger_issues(_writer(script, ledger), SOURCE) == []


# Stage 7: CTA and Director


@pytest.mark.parametrize(
    "cta",
    [
        "Drop a comment with PIPELINE to get the full system breakdown.",
        "Drop a comment with THREAT to get my breakdown of the LLM ATT&CK framework.",
        "The checklist is pinned. Grab the two tells that expose a fake model output there.",
    ],
)
def test_promised_asset_ctas_fail(cta):
    assert cta_issue(cta) is not None


@pytest.mark.parametrize(
    "cta",
    [
        "Save this for your next AI project.",
        "What would you check first? Comment below.",
        "Follow for more.",
    ],
)
def test_plain_ctas_pass(cta):
    assert cta_issue(cta) is None


def test_storyboard_drops_unsupported_visuals_and_tags():
    storyboard = DirectorStoryboardContract(
        opening_visual_hook="Clean text card with the question",
        total_duration_seconds=12.0,
        cues=[
            {
                "beat_index": 1,
                "start_second": 0.0,
                "end_second": 4.0,
                "spoken_line": "No novel capabilities [ev_art_1].",
                "visual_type": "benchmark_chart",
                "visual_description": "Bar chart of capability gains",
                "on_screen_text": "Zero Novel Capabilities [ev_art_1]",
            },
            {
                "beat_index": 2,
                "start_second": 4.0,
                "end_second": 8.0,
                "spoken_line": "Models scan patterns.",
                "visual_type": "code_diff",
                "visual_description": "Python code scanning genome files",
                "on_screen_text": "Pattern scanners",
            },
            {
                "beat_index": 3,
                "start_second": 8.0,
                "end_second": 12.0,
                "spoken_line": "The 2025 report found this.",
                "visual_type": "benchmark_chart",
                "visual_description": "Chart labelled with the 2025 report year",
                "on_screen_text": "2025 report",
            },
        ],
    )
    source = (
        SOURCE
        + " We haven't had a new class of antibiotics. The 2025 report found this."
    )
    cues = sanitize_storyboard(
        storyboard, source, "No novel capabilities. Models scan patterns."
    ).cues
    assert [c.visual_type for c in cues] == ["diagram", "diagram", "diagram"]
    assert "[ev_" not in cues[0].spoken_line + cues[0].on_screen_text


def test_overlay_cannot_add_a_claim():
    script = "Your prompt is doing repeat work."
    assert overlay_is_grounded("PROMPT REPEAT WORK", script)
    assert not overlay_is_grounded("STOP BUILDING TOY TRANSFORMERS", script)


# Stage 6: Verifier gate


def test_verifier_flags_block_and_missing_verifier_is_not_fact_checked():
    flagged = VerifierOutput(
        claims=[
            {
                "sentence": "Discovery took hours.",
                "verdict": "overstated",
                "reason": "Only the initial search.",
            }
        ]
    )
    assert verifier_issues(flagged)[0].issue.startswith("Fact check:")
    assert verifier_issues(None)[0].issue.startswith("Not fact-checked")


def _chain(verdicts):
    """Run the AI Engineering chain with a mock model. verdicts lists flagged sentences per Verifier call."""
    plugin = DomainPluginRegistry().get("ai_engineering")
    good = (
        "The initial search can drop from years to hours. " * 12
        + "Save this for your next AI project."
    )
    calls = {"writer": 0, "verifier": 0}

    def runner(prompt: str, system: str, role: str = "") -> str:
        if role == "strategist":
            return strategist_reply("reduce the initial search for candidate molecules")
        if role == "writer":
            calls["writer"] += 1
            ledger = [
                (
                    {
                        "sentence": s,
                        "type": "source_fact",
                        "quote": "can reduce the initial search for candidate molecules from years to hours",
                    }
                    if "initial search" in s
                    else {"sentence": s, "type": "editorial", "quote": None}
                )
                for s in sentences(good)
            ]
            return json.dumps(
                {
                    "hook_spoken": "The initial search can drop from years to hours.",
                    "body_spoken": good,
                    "call_to_action": "Save this for your next AI project.",
                    "estimated_duration_sec": 50,
                    "full_script": good,
                    "word_count": 1,
                    "key_takeaway": "Models rank candidates.",
                    "claim_ledger": ledger,
                }
            )
        if role == "verifier":
            flagged = verdicts[min(calls["verifier"], len(verdicts) - 1)]
            calls["verifier"] += 1
            return verifier_reply(good, flagged)
        if role == "strategist_critique":
            return json.dumps(
                {
                    "hook_tension_score": 9,
                    "info_density_score": 9,
                    "value_delta_score": 9,
                    "technical_precision_score": 9,
                    "sentiment_summary": "Strong",
                    "failing_sections": [],
                }
            )
        return "{}"

    topic = ProductionTopic(
        title="AI antibiotic search", raw_context=SOURCE, status="pinned"
    )
    return (
        EducationTrackPlugin().execute_chain(
            topic, llm_runner=runner, domain_plugin=plugin
        ),
        calls,
    )


def test_verifier_flag_blocks_approval_even_with_high_style_scores():
    flagged = ("Save this for your next AI project.",)
    result, calls = _chain([flagged])
    assert result.critique.approved is False
    assert any(
        f.issue.startswith("Fact check:") for f in result.critique.failing_sections
    )
    # The same flag after one revision means no improvement, so the loop stops early.
    assert calls["writer"] == 2


def test_supported_script_passes():
    result, _ = _chain([()])
    assert result.critique.approved is True
