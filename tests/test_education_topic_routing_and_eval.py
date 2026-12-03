"""Batch 3: teachability gate, format routing, focused profile, and the golden-set benchmark."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from content_creation.api.app import create_app
from content_creation.api.dependencies import get_service_client
from content_creation.tracks.education.domain_plugins import DomainPluginRegistry
from content_creation.tracks.education.prompt_overlay import compose_overlay_prompt
from content_creation.tracks.education.teachability import assess_topic, route_format

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "eval_education", ROOT / "scripts" / "eval_education.py"
)
assert spec is not None and spec.loader is not None
eval_education = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eval_education)


@pytest.mark.parametrize(
    ("title", "excerpt", "url", "status"),
    [
        (
            "OpenAI appoints Jill Hazelbaker as Chief Corporate Affairs Officer",
            "She will lead global communications.",
            "https://x",
            "weak",
        ),
        ("Some topic", "unknown", None, "blocked"),
        ("Some topic", "unknown", "https://example.com", "weak"),
        (
            "How a stale cache took down a chatbot",
            "A support bot returned outdated refund policies for six hours because the cache key ignored the document version.",
            None,
            "ready",
        ),
        (
            "SentinelOne cuts malware analysis from weeks to hours",
            "With OpenAI Daybreak, SentinelOne cuts weeks of malware analysis to hours, creating capacity to investigate more threats.",
            None,
            "ready",
        ),
        (
            "Hoax: Fake Russian troll error message",
            "OpenAI banned an account that likely originated in the US and used AI to create a fake ChatGPT error message.",
            None,
            "ready",
        ),
        (
            "Bringing the magic of AI to Mattel's iconic brands",
            "OpenAI and Mattel are partnering to integrate AI into iconic brands such as Barbie and Hot Wheels.",
            None,
            "weak",
        ),
        (
            "Join us for OpenAI's first developer conference on November 6",
            "Developer registration for in-person attendance will open in the coming weeks and keynote details follow.",
            None,
            "weak",
        ),
    ],
)
def test_teachability(title, excerpt, url, status):
    assert assess_topic(title, excerpt, url)[0] == status


def test_format_routing():
    formats = list(DomainPluginRegistry().get("ai_engineering").content_formats)
    assert (
        route_format("Chatbot outage", "The incident was a cache failure.", formats)[0]
        == "production_postmortem"
    )
    assert (
        route_format(
            "Serving at scale", "Pipeline latency and throughput in serving.", formats
        )[0]
        == "system_design"
    )


def test_focus_keeps_one_persona_and_pain_point():
    plugin = DomainPluginRegistry().get("ai_engineering")
    full = compose_overlay_prompt("Base", role="writer", domain_plugin=plugin)
    focused = compose_overlay_prompt(
        "Base",
        role="writer",
        domain_plugin=plugin,
        focus_text="RAG latency interview tradeoffs",
    )
    assert full.count("\n- ", full.index("AUDIENCE PAIN POINTS")) > focused.count(
        "\n- ", focused.index("AUDIENCE PAIN POINTS")
    )
    pains = focused.split("AUDIENCE PAIN POINTS:")[1].split("\n\n")[0]
    assert pains.count("\n- ") == 1


def test_topics_api_adds_teachability_for_education_only():
    client = MagicMock()
    client.list_scored_topics.return_value = [
        SimpleNamespace(
            id="t1",
            title="Lab appoints a new officer",
            source="openai",
            url="https://x",
            category="news",
            excerpt="An AI lab appointed a new officer.",
            priority_score=1.0,
            status="scored",
        )
    ]
    client.list_staged_topics.return_value = []
    app = create_app()
    app.dependency_overrides[get_service_client] = lambda: client
    api = TestClient(app)
    edu = api.get("/topics", params={"strategy": "education"}).json()
    assert edu[0]["teachability"] == "weak"
    assert api.get("/topics").json()[0]["teachability"] is None


def test_golden_set_splits_and_offline_benchmark(tmp_path, monkeypatch):
    cases = eval_education.load_cases("all")
    assert len(cases) == 12
    assert sum(c["split"] == "holdout" for c in cases) == 4
    monkeypatch.setattr(eval_education, "OUTPUT", tmp_path)
    assert eval_education.main([]) == 0
    assert list(tmp_path.glob("education_offline_*.md"))


def test_gates_catch_forbidden_claims_and_risky_shape():
    case = next(
        c for c in eval_education.load_cases("all") if c["id"] == "fake-error-hoax"
    )
    gates = eval_education.gate_metrics(
        case, "OpenAI spotted it in seconds. The checklist is pinned."
    )
    assert not gates["gates_passed"] and "in seconds" in gates["forbidden_claims"]
    risks = eval_education.drop_off_risks(
        "This opening sentence keeps going far too long before it ever gets to the point. Then it ends."
    )
    assert any(r.startswith("hook") for r in risks)


def test_owner_agreement_without_labels():
    assert eval_education.owner_agreement([])["compared"] == 0
