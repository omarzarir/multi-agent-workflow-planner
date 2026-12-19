"""Unit tests: individual agents, schemas, scoring, input validation."""
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from agents import (build_funding_agent, build_pitch_agent, build_research_agent, build_review_agent)
from agents.llm import OfflineDemoLLM
from models.schemas import (REQUIRED_SLIDE_TITLES, FundingReport, PitchDeck, ResearchReport,
                            ReviewResult, StartupProfile)
from monitoring.logger import WorkflowLogger
from orchestration.crew import StageError, run_stage
from orchestration.feedback import find_unsupported_claims, needs_refinement, score_workflow
from tasks.funding_task import build_funding_task
from tasks.pitch_task import build_pitch_task
from tasks.research_task import build_research_task
from utils.config import get_settings
from utils.funding_catalog import load_catalog, shortlist


def _logger(p):
    return WorkflowLogger("wf_test", p.startup_id, p.name, get_settings().logs_dir)


def _run(agent, task, model, p, name):
    return run_stage(agent=agent, task=task, model=model, logger=_logger(p), agent_name=name,
                     task_name=name, input_summary="test")[0]


def test_research_agent_output_is_valid_and_honest(sample_profile):
    llm = OfflineDemoLLM()
    a = build_research_agent(llm)
    r = _run(a, build_research_task(a, sample_profile), ResearchReport, sample_profile, "Research Agent")
    assert len(r.competitors) >= 3 and len(r.pain_points) >= 3 and len(r.limitations) >= 1
    assert all(c.verified is False for c in r.competitors)          # no invented verified competitors
    assert "%" not in r.industry_overview + r.market_opportunity    # no invented statistics
    assert "OFFLINE" in r.data_status


def test_funding_agent_only_uses_catalog_urls(sample_profile):
    llm = OfflineDemoLLM()
    ra, fa = build_research_agent(llm), build_funding_agent(llm)
    rt = build_research_task(ra, sample_profile)
    _run(ra, rt, ResearchReport, sample_profile, "Research Agent")
    f = _run(fa, build_funding_task(fa, sample_profile, [rt]), FundingReport, sample_profile, "Funding Advisor")
    catalog_urls = {e["url"] for e in load_catalog()["entries"] if e["url"]}
    assert len(f.opportunities) >= 3
    for o in f.opportunities:
        assert o.url == "" or o.url in catalog_urls
        assert o.verification_status in ("catalog_unverified", "illustrative")
        assert o.verified_on is None                                  # nothing falsely 'verified'
        assert "$" not in o.eligibility                               # no invented amounts


def test_funding_shortlist_is_region_aware(sample_profile, other_profile):
    india = {e["id"] for e in shortlist(sample_profile, 10)}
    brazil = {e["id"] for e in shortlist(other_profile, 10)}
    assert "sisfs" in india and "sisfs" not in brazil
    assert "sbir" not in india


def test_pitch_agent_needs_upstream_context(sample_profile):
    llm = OfflineDemoLLM()
    pa = build_pitch_agent(llm)
    with pytest.raises(StageError):   # no research/funding in context -> graceful, explicit failure
        _run(pa, build_pitch_task(pa, sample_profile, []), PitchDeck, sample_profile, "Pitch Coach")


def test_pitch_deck_has_15_required_slides_in_order(sample_profile):
    llm = OfflineDemoLLM()
    ra, fa, pa = build_research_agent(llm), build_funding_agent(llm), build_pitch_agent(llm)
    rt = build_research_task(ra, sample_profile)
    _run(ra, rt, ResearchReport, sample_profile, "R")
    ft = build_funding_task(fa, sample_profile, [rt])
    _run(fa, ft, FundingReport, sample_profile, "F")
    d = _run(pa, build_pitch_task(pa, sample_profile, [rt, ft]), PitchDeck, sample_profile, "P")
    assert [s.title for s in d.slides] == REQUIRED_SLIDE_TITLES


def test_review_agent_instantiates():
    assert build_review_agent(OfflineDemoLLM()).role


def test_quality_score_methodology_bounds_and_weights(sample_profile):
    from agents import offline_content as oc
    r = oc.make_research(sample_profile)
    f = oc.make_funding(sample_profile, shortlist(sample_profile))
    draft = oc.make_draft_deck(sample_profile, r, f)
    rv = score_workflow(sample_profile, r, f, draft, 80)
    assert 0 <= rv.overall <= 100
    assert sum(rv.criterion_max.values()) == 100
    assert abs(sum(rv.criterion_scores.values()) - rv.overall) < 0.11
    assert rv.passed is False                                         # a first draft must be flagged
    refined = oc.refine_deck(draft, rv, sample_profile, r, f, 1)
    rv2 = score_workflow(sample_profile, r, f, refined, 80)
    assert rv2.overall > rv.overall and rv2.passed


def test_unsupported_claim_detection(sample_profile):
    from agents import offline_content as oc
    r = oc.make_research(sample_profile)
    f = oc.make_funding(sample_profile, shortlist(sample_profile))
    d = oc.make_draft_deck(sample_profile, r, f)
    d.slides[4].key_points.append("Market will reach 40% adoption by 2030")
    d.slides[4].key_points.append("Revenue target [ASSUMPTION: 40% adoption is a guess]")
    found = [t for t, _ in find_unsupported_claims(d, r, sample_profile)]
    assert any("40% adoption by 2030" in t for t in found)
    assert not any("[ASSUMPTION" in t for t in found)               # tagged claims are allowed


def test_needs_refinement_decision_rule():
    rv = ReviewResult(overall=60, threshold=80, passed=False)
    assert needs_refinement(rv, 0, 2)[0] is True
    assert needs_refinement(rv, 2, 2)[0] is False                    # cap reached
    assert needs_refinement(ReviewResult(overall=90, threshold=80, passed=True), 0, 2)[0] is False


@pytest.mark.parametrize("field,value", [("name", "x"), ("funding_requirement_usd", -5),
                                         ("funding_requirement_usd", 0), ("description", "too short"),
                                         ("stage", "Unicorn")])
def test_invalid_startup_inputs_rejected(sample_profile, field, value):
    data = json.loads(sample_profile.model_dump_json())
    data[field] = value
    with pytest.raises(ValidationError):
        StartupProfile(**data)


def test_max_refinements_hard_capped(monkeypatch):
    monkeypatch.setenv("MAX_REFINEMENTS", "9")
    assert get_settings().max_refinements == 2


def test_unknown_provider_rejected(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "nope")
    with pytest.raises(ValueError):
        get_settings()


def _sample_profile():
    from models.schemas import StartupProfile
    raw = json.loads((Path(__file__).resolve().parents[1] / "data/samples/sample_startup.json").read_text())
    return StartupProfile(**raw)


# ---------------------------------------------------------------- live web search (mocked network)
def _fake_rows(query, max_results, backend="auto"):
    return [{"title": f"Page for {query[:20]}", "href": f"https://example.org/{abs(hash(query)) % 1000}/a", "body": "KrishiLink-like platform snippet"},
            {"title": "Dup", "href": "https://example.org/dup", "body": "dup"},
            {"title": "Bad scheme", "href": "javascript:alert(1)", "body": "x"}]


def test_web_search_collects_only_real_http_urls(monkeypatch):
    from utils import web_search as ws
    from models.schemas import StartupProfile
    monkeypatch.setattr(ws, "_ddgs_text", _fake_rows)
    p = _sample_profile()
    srcs, note = ws.search_sources(p)
    assert srcs and all(s.url.startswith("https://") for s in srcs)
    assert len({s.url for s in srcs}) == len(srcs)  # de-duplicated
    assert not any("javascript" in s.url for s in srcs)


def test_web_search_failure_is_graceful(monkeypatch):
    from utils import web_search as ws
    from models.schemas import StartupProfile

    def boom(q, n, b="auto"):
        raise RuntimeError("no network")
    monkeypatch.setattr(ws, "_ddgs_text", boom)
    p = _sample_profile()
    srcs, note = ws.search_sources(p)
    assert srcs == [] and "no usable results" in note.lower()


def test_workflow_attaches_only_retrieved_sources(monkeypatch, tmp_path):
    from orchestration.workflow import WorkflowOrchestrator
    from utils import web_search as ws
    import json
    monkeypatch.setenv("WEB_SEARCH", "on")
    monkeypatch.setattr(ws, "_ddgs_text", _fake_rows)
    res = WorkflowOrchestrator().run(_sample_profile())
    x = res.research
    assert x.web_sources and x.sources == [w.url for w in x.web_sources]
    assert x.data_status.startswith("LIVE WEB SEARCH")
    assert any("Offline demo LLM did not read" in l for l in x.limitations)  # honest about offline template text
    assert all(c.verified is False for c in x.competitors)


def test_workflow_search_failure_is_stated(monkeypatch):
    from orchestration.workflow import WorkflowOrchestrator
    from utils import web_search as ws
    import json
    monkeypatch.setenv("WEB_SEARCH", "on")
    monkeypatch.setattr(ws, "_ddgs_text", lambda q, n, b="auto": (_ for _ in ()).throw(RuntimeError("blocked")))
    res = WorkflowOrchestrator().run(_sample_profile())
    assert res.status == "completed"
    assert res.research.data_status.startswith("WEB SEARCH ATTEMPTED BUT NO SOURCES")
    assert res.research.sources == []


def test_web_search_auto_is_off_for_offline_provider(monkeypatch):
    from utils.web_search import web_search_enabled
    monkeypatch.delenv("WEB_SEARCH", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "offline")
    assert web_search_enabled() is False
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    assert web_search_enabled() is True


def test_web_search_skips_relative_redirects_and_tries_next_backend(monkeypatch):
    from utils import web_search as ws
    calls = []

    def fake(query, n, backend="auto"):
        calls.append(backend)
        if backend == "duckduckgo":  # returns relative tracking links only -> unusable
            return [{"title": "t", "href": "/go/v1/AZrftd", "body": "x"}]
        return [{"title": "Real page", "href": "https://example.org/real", "body": "ok"}]
    monkeypatch.setattr(ws, "_ddgs_text", fake)
    rows, backend, err = ws.search_one("q", 3)
    assert calls[:2] == ["duckduckgo", "brave"] and backend == "brave" and err == ""
    assert rows[0]["href"] == "https://example.org/real"


def test_web_search_all_backends_unusable(monkeypatch):
    from utils import web_search as ws
    monkeypatch.setattr(ws, "_ddgs_text", lambda q, n, b="auto": [{"title": "t", "href": "/go/x", "body": ""}])
    rows, backend, err = ws.search_one("q", 3)
    assert rows == [] and "no absolute http(s) links" in err