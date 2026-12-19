"""End-to-end orchestration:

Founder input -> Research Agent -> Funding Advisor -> Pitch Coach (draft) -> Quality Review
   -> [score < threshold?] -> Pitch Coach (refine) -> Quality Review ... (max 2 refinements)
   -> validated final deck.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, List, Optional

from agents import (build_funding_agent, build_pitch_agent, build_research_agent, build_review_agent)
from agents import offline_content as oc
from agents.llm import build_llm
from memory.retrieval import ContextRetriever
from memory.vector_store import VectorMemory
from models.schemas import (DeckVersion, FundingReport, PitchDeck, ResearchReport, ReviewResult,
                            StageRecord, StartupProfile, WorkflowResult)
from monitoring.logger import WorkflowLogger
from orchestration.crew import StageError, inject_output, run_stage
from orchestration.feedback import needs_refinement, score_workflow
from tasks.funding_task import build_funding_task
from tasks.pitch_task import build_pitch_task, build_refine_task
from tasks.research_task import build_research_task
from utils.web_search import search_sources, web_search_enabled
from tasks.review_task import build_review_task
from utils.config import Settings, get_settings
from utils.helpers import new_id, now_iso, truncate


# ---- persistence of finished workflow results (for the UI / reports) ------------------
def _results_dir(settings: Settings) -> Path:
    d = settings.data_dir / "workflows"
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_result(result: WorkflowResult, settings: Optional[Settings] = None) -> Path:
    p = _results_dir(settings or get_settings()) / f"{result.workflow_id}.json"
    p.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    return p


def load_results(settings: Optional[Settings] = None) -> List[WorkflowResult]:
    out = []
    for p in sorted(_results_dir(settings or get_settings()).glob("wf_*.json")):
        try:
            out.append(WorkflowResult.model_validate_json(p.read_text(encoding="utf-8")))
        except Exception:  # noqa: BLE001 - skip corrupt files
            continue
    return sorted(out, key=lambda r: r.started_at, reverse=True)


# ---- shared context -----------------------------------------------------------------------
class SharedContext:
    """Single source of truth for one workflow run; every agent reads from / writes to it."""

    def __init__(self, profile: StartupProfile):
        self.profile = profile
        self.research: Optional[ResearchReport] = None
        self.funding: Optional[FundingReport] = None
        self.versions: List[DeckVersion] = []
        self.stages: List[StageRecord] = []
        self.errors: List[str] = []


def _attach_web_sources(r: ResearchReport, found: list, note: str, provider: str, searched: bool) -> None:
    """Make `sources` trustworthy: only URLs that code actually retrieved can appear in the report."""
    if not searched:
        return
    r.web_sources = list(found)
    r.sources = [w.url for w in found]  # replaces anything the LLM wrote
    corpus = " ".join(f"{w.title} {w.snippet}" for w in found).lower()
    for c in r.competitors:  # a competitor is 'verified' only if a retrieved snippet actually names it
        c.verified = bool(c.verified and found and c.name.lower() in corpus)
    if "FALLBACK" in r.data_status:
        return  # keep the fallback notice; sources (if any) are still attached above
    if found:
        r.data_status = (f"LIVE WEB SEARCH: {len(found)} source(s) retrieved on {found[0].retrieved_at} via ddgs "
                         f"(search-engine snippets, not independently verified). Synthesis by the LLM.")
        r.limitations.append("Sources are search-engine snippets; pages were not opened or fact-checked, and "
                             "market figures should be confirmed at the cited URLs before use")
        if provider == "offline":
            r.limitations.append("Offline demo LLM did not read these results: the text is template content; "
                                 "the listed sources are only what the search returned")
    else:
        r.data_status = "WEB SEARCH ATTEMPTED BUT NO SOURCES OBTAINED - report is LLM knowledge only."
        r.limitations.insert(0, note or "Web search returned no results")


def _doc_text_research(r: ResearchReport) -> str:
    comp = "\n".join(f"- {c.name} ({c.category}): strengths {c.strengths}; gaps {c.weaknesses}" for c in r.competitors)
    return (f"INDUSTRY OVERVIEW\n{r.industry_overview}\n\nTRENDS\n" + "\n".join(f"- {t}" for t in r.market_trends) +
            f"\n\nMARKET OPPORTUNITY\n{r.market_opportunity}\n\nTARGET AUDIENCE\n{r.target_audience}\n\nCOMPETITORS\n{comp}\n\n"
            "PAIN POINTS\n" + "\n".join(f"- {t}" for t in r.pain_points) + "\n\nOPPORTUNITIES\n" +
            "\n".join(f"- {t}" for t in r.business_opportunities) + "\n\nLIMITATIONS\n" + "\n".join(f"- {t}" for t in r.limitations))


def _doc_text_funding(f: FundingReport) -> str:
    rows = "\n\n".join(f"{o.name} ({o.organisation}) [{o.category}; {o.verification_status}]\nURL: {o.url or 'n/a'}\n"
                       f"Relevance: {o.relevance}" for o in f.opportunities)
    return f"FUNDING STRATEGY\n{f.funding_strategy}\n\n{rows}"


def _doc_text_deck(d: PitchDeck) -> str:
    body = "\n\n".join(f"Slide {s.number}: {s.title}\n" + "\n".join(f"- {k}" for k in s.key_points) for s in d.slides)
    return f"VALUE PROPOSITION\n{d.value_proposition}\n\n{body}\n\nASSUMPTIONS\n" + "\n".join(f"- {a}" for a in d.assumptions)


# ---- orchestrator -----------------------------------------------------------------------------
class WorkflowOrchestrator:
    def __init__(self, memory: Optional[VectorMemory] = None, llm=None, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self.memory = memory or VectorMemory()
        self.llm = llm or build_llm(self.settings)
        self._last_review_rec: Optional[StageRecord] = None

    def run(self, profile: StartupProfile, on_progress: Optional[Callable[[str], None]] = None) -> WorkflowResult:
        s = self.settings
        wf_id = new_id("wf_")
        log = WorkflowLogger(wf_id, profile.startup_id, profile.name, s.logs_dir)
        retr = ContextRetriever(self.memory, log)
        ctx = SharedContext(profile)
        result = WorkflowResult(workflow_id=wf_id, startup=profile, status="running", llm_provider=s.llm_provider)
        log.workflow_started(s.llm_provider, s.quality_threshold, s.max_refinements)

        def progress(msg: str):
            if on_progress:
                on_progress(msg)

        def store(doc_type: str, text: str, title: str):
            n = self.memory.add_document(profile.startup_id, doc_type, text, workflow_id=wf_id, title=title)
            log.memory_store(doc_type, n)

        try:
            research_agent = build_research_agent(self.llm)
            funding_agent = build_funding_agent(self.llm)
            pitch_agent = build_pitch_agent(self.llm)
            review_agent = build_review_agent(self.llm)

            # ---------------- Stage 1: Research ----------------
            q = f"{profile.industry} {profile.problem} {profile.target_audience}"
            # Retrieve PRIOR sessions of this startup first (isolation: filtered by startup_id).
            mem = retr.context_block(profile.startup_id, q, doc_types=["research", "pitch", "profile"], k=3)
            store("profile", profile.model_dump_json(indent=2), "Startup profile")
            web_sources, web_note = [], ""
            if web_search_enabled():
                progress("Research Agent: searching the web for sources...")
                web_sources, web_note = search_sources(profile)
                log.event("web_search", sources=len(web_sources), note=web_note or "ok",
                          urls=[w.url for w in web_sources][:10])
            r_task = build_research_task(research_agent, profile, mem, web_sources)
            try:
                ctx.research, rec = run_stage(agent=research_agent, task=r_task, model=ResearchReport, logger=log,
                                              agent_name="Research Agent", task_name="market_research",
                                              input_summary=f"Startup profile ({profile.industry}, {profile.location})"
                                                            + (" + retrieved memory" if mem else ""),
                                              on_progress=progress)
            except StageError as exc:  # graceful degradation: founder-input-only research
                ctx.errors.append(str(exc))
                ctx.research = oc.make_research(profile)
                ctx.research.data_status = "FALLBACK: the Research Agent failed; built from founder inputs only."
                ctx.research.limitations.insert(0, "Research Agent failed - this report is a fallback")
                inject_output(r_task, research_agent, ctx.research)  # downstream agents still get context
                rec = StageRecord(stage="market_research", agent="Research Agent", status="fallback",
                                  started_at=now_iso(), ended_at=now_iso(), duration_s=0.0,
                                  output_summary="Fallback research built from founder inputs", error=str(exc))
            _attach_web_sources(ctx.research, web_sources, web_note, s.llm_provider, web_search_enabled())
            ctx.stages.append(rec)
            store("research", _doc_text_research(ctx.research), "Market research report")
            log.handoff("Research Agent", "Funding Advisor", rec.output_summary, "ResearchReport")

            # ---------------- Stage 2: Funding ----------------
            mem = retr.context_block(profile.startup_id, f"funding grants accelerator {profile.stage.value} {profile.location}",
                                     doc_types=["funding", "research"], k=3)
            f_task = build_funding_task(funding_agent, profile, [r_task], mem)
            try:
                ctx.funding, rec = run_stage(agent=funding_agent, task=f_task, model=FundingReport, logger=log,
                                             agent_name="Funding Advisor", task_name="funding_recommendations",
                                             input_summary="Startup profile + ResearchReport + catalog shortlist",
                                             on_progress=progress)
            except StageError as exc:
                from utils.funding_catalog import shortlist
                ctx.errors.append(str(exc))
                ctx.funding = oc.make_funding(profile, shortlist(profile))
                ctx.funding.notes.insert(0, "FALLBACK: Funding Advisor failed; deterministic catalog match used")
                inject_output(f_task, funding_agent, ctx.funding)
                rec = StageRecord(stage="funding_recommendations", agent="Funding Advisor", status="fallback",
                                  started_at=now_iso(), ended_at=now_iso(), duration_s=0.0,
                                  output_summary="Fallback: deterministic catalog match", error=str(exc))
            ctx.stages.append(rec)
            store("funding", _doc_text_funding(ctx.funding), "Funding recommendations")
            log.handoff("Funding Advisor", "Pitch Coach", rec.output_summary, "FundingReport")

            # ---------------- Stage 3: Pitch draft ----------------
            mem = retr.context_block(profile.startup_id, f"pitch deck value proposition {profile.name}",
                                     doc_types=["pitch"], k=2)
            p_task = build_pitch_task(pitch_agent, profile, [r_task, f_task], mem)
            deck, rec = run_stage(agent=pitch_agent, task=p_task, model=PitchDeck, logger=log,
                                  agent_name="Pitch Coach", task_name="pitch_deck_draft",
                                  input_summary="Startup profile + ResearchReport + FundingReport",
                                  on_progress=progress)
            ctx.stages.append(rec)
            log.handoff("Pitch Coach", "Quality Review Agent", rec.output_summary, "PitchDeck v1")

            # ---------------- Stage 4+: Review / refine loop ----------------
            refinements = 0
            current_task = p_task
            while True:
                review = self._review(review_agent, profile, ctx, deck, current_task, [r_task, f_task],
                                      log, progress, refinements)
                ctx.versions.append(DeckVersion(attempt=refinements, deck=deck, review=review))
                ctx.stages.append(self._last_review_rec)
                refine, decision = needs_refinement(review, refinements, s.max_refinements)
                log.feedback(refinements, review.overall, review.threshold, review.passed,
                             [f"[{i.severity}] {i.criterion}: {i.message}" for i in review.issues], decision)
                if not refine:
                    break
                refinements += 1
                log.handoff("Quality Review Agent", "Pitch Coach", f"Feedback: {len(review.issues)} issues, "
                            f"score {review.overall}", f"ReviewResult (attempt {refinements})")
                rf_task = build_refine_task(pitch_agent, profile, [r_task, f_task, current_task], review, refinements)
                deck, rec = run_stage(agent=pitch_agent, task=rf_task, model=PitchDeck, logger=log,
                                      agent_name="Pitch Coach", task_name=f"pitch_deck_refinement_{refinements}",
                                      input_summary=f"Previous deck v{deck.version} + reviewer feedback ({len(review.issues)} issues)",
                                      on_progress=progress)
                ctx.stages.append(rec)
                log.handoff("Pitch Coach", "Quality Review Agent", rec.output_summary, f"PitchDeck v{deck.version}")
                current_task = rf_task

            # ---------------- Validation + acceptance ----------------
            best = max(ctx.versions, key=lambda v: (v.review.overall, v.attempt))
            final = ctx.versions[-1] if ctx.versions[-1].review.passed else best
            status = "completed" if final.review.passed else "completed_below_threshold"
            store("pitch", _doc_text_deck(final.deck), f"Pitch deck v{final.deck.version}")
            store("review", final.review.summary + "\n" + "\n".join(i.message for i in final.review.issues), "Quality review")
            result.research, result.funding = ctx.research, ctx.funding
            result.versions = ctx.versions
            result.final_deck, result.final_review = final.deck, final.review
            result.status = status
        except Exception as exc:  # noqa: BLE001 - unrecoverable (e.g. Pitch Coach failed twice)
            log.error("workflow", f"{type(exc).__name__}: {exc}")
            ctx.errors.append(f"{type(exc).__name__}: {exc}")
            result.research, result.funding, result.versions = ctx.research, ctx.funding, ctx.versions
            result.status = "failed"
        result.stages, result.errors, result.ended_at = ctx.stages, ctx.errors, now_iso()
        log.workflow_completed(result.status, result.final_review.overall if result.final_review else None,
                               result.refinement_count)
        save_result(result, s)
        return result

    # -- helper: one review stage ----------------------------------------------------------------
    def _review(self, agent, profile, ctx, deck, deck_task, base_ctx, log, progress, attempt) -> ReviewResult:
        s = self.settings
        rubric = score_workflow(profile, ctx.research, ctx.funding, deck, s.quality_threshold)
        t = build_review_task(agent, profile, [*base_ctx, deck_task], s.quality_threshold, rubric.model_dump_json(indent=2))
        llm_review, rec = run_stage(agent=agent, task=t, model=ReviewResult, logger=log,
                                    agent_name="Quality Review Agent",
                                    task_name="quality_review" if attempt == 0 else f"quality_review_after_refinement_{attempt}",
                                    input_summary=f"Research + Funding + PitchDeck v{deck.version}", on_progress=progress)
        # Authoritative score = deterministic rubric; reviewer's text is kept as commentary.
        final = rubric.model_copy(deep=True)
        if llm_review.summary and llm_review.summary != rubric.summary:
            final.summary = f"{rubric.summary} Reviewer commentary: {truncate(llm_review.summary, 400)}"
        self._last_review_rec = rec
        return final
