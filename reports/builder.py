"""Format-neutral report content. PDF and DOCX generators both render these blocks."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from models.schemas import WorkflowResult
from utils.helpers import format_usd

Block = Tuple[str, Any]  # ("h1"|"h2"|"p"|"bullets"|"table", payload)

PROJECT_TITLE = "Startup Accelerator AI - Multi-Agent Workflow Planner"
REPORT_TYPES = {
    "market_research": "Market Research Report",
    "funding": "Funding Recommendation Report",
    "pitch_deck": "Complete Pitch Deck Outline",
    "agent_activity": "Agent Activity Report",
    "workflow_execution": "Workflow Execution Report",
}


def _profile_table(r: WorkflowResult) -> Block:
    p = r.startup
    rows = [["Startup", p.name], ["Industry", p.industry], ["Stage", p.stage.value], ["Location", p.location],
            ["Funding requirement", format_usd(p.funding_requirement_usd)], ["Target audience", p.target_audience],
            ["Business model", p.business_model], ["Problem", p.problem], ["Solution", p.solution]]
    return ("table", {"header": ["Field", "Value"], "rows": rows})


def _quality_blocks(r: WorkflowResult) -> List[Block]:
    rv = r.final_review
    if not rv:
        return [("h2", "Quality review results"), ("p", "No quality review was produced for this run.")]
    rows = [[k.replace("_", " ").title(), f"{rv.criterion_scores.get(k, 0)} / {rv.criterion_max.get(k, 0)}"]
            for k in rv.criterion_max]
    rows.append(["TOTAL", f"{rv.overall} / 100 (threshold {rv.threshold}) - {'PASSED' if rv.passed else 'BELOW THRESHOLD'}"])
    blocks: List[Block] = [("h2", "Quality review results"), ("p", rv.summary),
                           ("table", {"header": ["Criterion", "Score"], "rows": rows})]
    if r.versions and len(r.versions) > 1:
        hist = [[("Original draft" if v.attempt == 0 else f"Refinement {v.attempt}"), f"v{v.deck.version}",
                 str(v.review.overall), "yes" if v.review.passed else "no"] for v in r.versions]
        blocks += [("p", "Score history across the feedback loop:"),
                   ("table", {"header": ["Version", "Deck", "Score", "Passed"], "rows": hist})]
    if rv.issues:
        blocks.append(("bullets", [f"[{i.severity}] {i.message}" for i in rv.issues[:15]]))
    return blocks


def _source_lines(x) -> List[str]:
    if x.web_sources:
        return [f"{w.title} - {w.url} (retrieved {w.retrieved_at})" for w in x.web_sources]
    return list(x.sources)


def _references(r: WorkflowResult) -> List[Block]:
    refs: List[str] = []
    if r.research:
        refs += _source_lines(r.research)
    if r.funding:
        refs += [f"{o.name} - {o.url} ({o.verification_status})" for o in r.funding.opportunities if o.url]
    refs.append("data/funding_catalog.json - curated list; URLs not live-checked; verify before use")
    return [("h2", "References"), ("bullets", refs)]


def _header(r: WorkflowResult, title: str, summary: str) -> List[Block]:
    return [("title", title), ("p", f"{PROJECT_TITLE}  |  Workflow {r.workflow_id}  |  LLM provider: {r.llm_provider}  |  "
                                    f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}"),
            ("h2", "Startup profile"), _profile_table(r), ("h2", "Executive summary"), ("p", summary)]


def _offline_note(r: WorkflowResult) -> List[Block]:
    if r.llm_provider == "offline":
        return [("p", "NOTE: Generated in OFFLINE DEMO MODE. Content is template-based from the founder's profile; "
                      "no live market data or real LLM was used.")]
    return []


def research_blocks(r: WorkflowResult) -> List[Block]:
    x = r.research
    if not x:
        return _header(r, "Market Research Report", "Research was not produced.")
    b = _header(r, "Market Research Report", f"{x.data_status} {x.market_opportunity}")
    b += _offline_note(r)
    b += [("h2", "Research findings"), ("h2", "Industry overview"), ("p", x.industry_overview),
          ("h2", "Market trends"), ("bullets", x.market_trends), ("h2", "Market opportunity"), ("p", x.market_opportunity),
          ("h2", "Target audience"), ("p", x.target_audience),
          ("h2", "Competitor analysis"),
          ("table", {"header": ["Competitor / category", "Type", "Strengths", "Weaknesses", "Verified"],
                     "rows": [[c.name, c.category, c.strengths, c.weaknesses, "yes" if c.verified else "no"] for c in x.competitors]}),
          ("h2", "Customer pain points"), ("bullets", x.pain_points),
          ("h2", "Business opportunities"), ("bullets", x.business_opportunities),
          ("h2", "Sources and limitations"), ("bullets", _source_lines(x)), ("bullets", x.limitations)]
    return b + _quality_blocks(r) + _references(r)


def funding_blocks(r: WorkflowResult) -> List[Block]:
    f = r.funding
    if not f:
        return _header(r, "Funding Recommendation Report", "Funding analysis was not produced.")
    b = _header(r, "Funding Recommendation Report", f.funding_strategy)
    b += _offline_note(r)
    b += [("h2", "Funding opportunities")]
    for o in f.opportunities:
        b.append(("h2", f"{o.name}"))
        b.append(("table", {"header": ["Field", "Detail"], "rows": [
            ["Organisation", o.organisation], ["Category", o.category], ["Eligibility", o.eligibility],
            ["Application process", o.application_process], ["Official URL", o.url or "n/a (illustrative)"],
            ["Relevance", o.relevance], ["Verification status", o.verification_status],
            ["Verified on", o.verified_on or "NOT VERIFIED"], ["Source", o.source]]}))
    b += [("h2", "Notes"), ("bullets", f.notes)]
    return b + _quality_blocks(r) + _references(r)


def pitch_blocks(r: WorkflowResult) -> List[Block]:
    d = r.final_deck
    if not d:
        return _header(r, "Complete Pitch Deck Outline", "No pitch deck was produced.")
    b = _header(r, "Complete Pitch Deck Outline", d.value_proposition)
    b += _offline_note(r)
    b += [("h2", "Pitch deck content")]
    for s in d.slides:
        b += [("h2", f"Slide {s.number}: {s.title}"), ("bullets", s.key_points)]
        if s.speaker_notes:
            b.append(("p", f"Speaker notes: {s.speaker_notes}"))
    b += [("h2", "Assumptions"), ("bullets", d.assumptions), ("h2", "Missing information the founder must provide"),
          ("bullets", d.missing_information)]
    if r.original and r.versions and len(r.versions) > 1:
        b += [("h2", "Original vs refined deck"),
              ("table", {"header": ["Aspect", "Original draft", "Final deck"], "rows": [
                  ["Deck version", f"v{r.original.deck.version}", f"v{d.version}"],
                  ["Quality score", str(r.original.review.overall), str(r.final_review.overall)],
                  ["Assumptions listed", str(len(r.original.deck.assumptions)), str(len(d.assumptions))],
                  ["Missing-info items", str(len(r.original.deck.missing_information)), str(len(d.missing_information))],
                  ["Unsupported claims flagged", str(len(r.original.review.unsupported_claims)), str(len(r.final_review.unsupported_claims))]]}),
              ("h2", "Change log"), ("bullets", d.change_log[:20])]
    return b + _quality_blocks(r) + _references(r)


def activity_blocks(r: WorkflowResult, events: Optional[List[Dict[str, Any]]] = None) -> List[Block]:
    ok = sum(s.status == "success" for s in r.stages)
    b = _header(r, "Agent Activity Report", f"{len(r.stages)} agent task(s) were executed; {ok} succeeded. "
                                           f"Final status: {r.status}.")
    b += [("h2", "Task executions"),
          ("table", {"header": ["Agent", "Task", "Status", "Duration (s)", "Output summary"],
                     "rows": [[s.agent, s.stage, s.status, str(s.duration_s), s.output_summary] for s in r.stages]})]
    if events:
        ho = [e for e in events if e["event_type"] == "handoff"]
        b += [("h2", "Agent handoffs"), ("table", {"header": ["From", "To", "Artifact", "Summary"],
              "rows": [[e["from_agent"], e["to_agent"], e["artifact"], e["payload_summary"]] for e in ho]})]
        mr = [e for e in events if e["event_type"] == "memory_retrieval"]
        b += [("h2", "Memory retrieval events"), ("table", {"header": ["Query", "Returned", "Doc types"],
              "rows": [[e["query"], str(e["returned"]), ",".join(e["doc_types"])] for e in mr]})]
    return b + _quality_blocks(r) + _references(r)


def workflow_blocks(r: WorkflowResult, events: Optional[List[Dict[str, Any]]] = None) -> List[Block]:
    b = _header(r, "Workflow Execution Report",
                f"Workflow {r.workflow_id} finished with status '{r.status}' after {r.refinement_count} refinement(s). "
                f"Started {r.started_at}; ended {r.ended_at}.")
    b += _offline_note(r)
    b += [("h2", "Execution sequence"), ("bullets", [f"{s.agent} -> {s.stage}: {s.status} ({s.duration_s}s)" for s in r.stages])]
    if events:
        fb = [e for e in events if e["event_type"] == "feedback"]
        b += [("h2", "Feedback history"), ("table", {"header": ["Attempt", "Score", "Threshold", "Decision"],
              "rows": [[str(e["attempt"]), str(e["score"]), str(e["threshold"]), e["decision"]] for e in fb]})]
        er = [e for e in events if e["event_type"] in ("error", "task_failed")]
        b += [("h2", "Errors and exceptions"), ("bullets", [f"{e.get('where') or e.get('agent')}: {e['error']}" for e in er] or ["None"])]
    b += _quality_blocks(r) + _references(r)
    return b


def build_report(kind: str, r: WorkflowResult, events: Optional[List[Dict[str, Any]]] = None) -> List[Block]:
    if kind == "market_research":
        return research_blocks(r)
    if kind == "funding":
        return funding_blocks(r)
    if kind == "pitch_deck":
        return pitch_blocks(r)
    if kind == "agent_activity":
        return activity_blocks(r, events)
    if kind == "workflow_execution":
        return workflow_blocks(r, events)
    raise ValueError(f"Unknown report type '{kind}'. Choose from {list(REPORT_TYPES)}")
