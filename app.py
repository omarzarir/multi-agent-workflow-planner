"""Startup Accelerator AI - Multi-Agent Workflow Planner (Streamlit front end).

Run:  streamlit run app.py
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

import pandas as pd
import streamlit as st
from pydantic import ValidationError

from memory.vector_store import VectorMemory
from models.schemas import REQUIRED_SLIDE_TITLES, Stage, StartupProfile, WorkflowResult
from monitoring import trace_visualizer as tv
from monitoring.logger import list_workflows, load_events
from orchestration.workflow import WorkflowOrchestrator, load_results
from reports.builder import REPORT_TYPES
from reports.docx_generator import generate_docx
from reports.pdf_generator import generate_pdf
from utils.config import get_settings

SETTINGS = get_settings()
SAMPLE_PATH = Path(__file__).parent / "data" / "samples" / "sample_startup.json"
PAGES = ["Dashboard", "Create Startup Profile", "Market Research", "Funding Advisor", "Pitch Deck Generator",
         "Agent Activity Monitor", "Workflow Visualisation", "Memory Management", "Reports and Downloads",
         "About Project"]

st.set_page_config(page_title="Startup Accelerator AI", page_icon="🚀", layout="wide")
st.markdown("""
<style>
 .block-container {padding-top: 1.4rem; max-width: 1250px;}
 .hero {background: linear-gradient(120deg,#1F3A5F,#2E86AB); color:#fff; padding:18px 24px; border-radius:14px; margin-bottom:14px;}
 .hero h2 {margin:0; color:#fff; font-size:1.55rem;} .hero p {margin:4px 0 0 0; opacity:.9;}
 .kpi {background:#fff; border:1px solid #E3E8EF; border-left:5px solid #2E86AB; border-radius:10px; padding:12px 16px;}
 .kpi .v {font-size:1.9rem; font-weight:700; color:#1F3A5F;} .kpi .l {font-size:.82rem; color:#5B6573; text-transform:uppercase; letter-spacing:.04em;}
 .badge {display:inline-block; padding:2px 10px; border-radius:12px; font-size:.78rem; font-weight:600; color:#fff;}
 .b-ok {background:#2D6A4F;} .b-warn {background:#E09F3E;} .b-bad {background:#C0392B;} .b-info {background:#2E86AB;}
 [data-testid="stSidebar"] {background:#F3F6FA;}
 @media (max-width: 800px){ .hero h2{font-size:1.2rem;} .kpi .v{font-size:1.4rem;} }
</style>""", unsafe_allow_html=True)


@st.cache_resource
def get_memory() -> VectorMemory:
    return VectorMemory()


def badge(text: str, kind: str = "info") -> str:
    return f'<span class="badge b-{kind}">{text}</span>'


def kpi(col, label: str, value) -> None:
    col.markdown(f'<div class="kpi"><div class="v">{value}</div><div class="l">{label}</div></div>', unsafe_allow_html=True)


def hero(title: str, sub: str) -> None:
    st.markdown(f'<div class="hero"><h2>{title}</h2><p>{sub}</p></div>', unsafe_allow_html=True)


def pick_workflow(key: str) -> Optional[WorkflowResult]:
    results = [r for r in load_results(SETTINGS)]
    if not results:
        st.info("No workflow has been run yet. Go to **Create Startup Profile** and run the workflow.")
        return None
    labels = {f"{r.startup.name} | {r.workflow_id} | {r.status} | {r.started_at[:16]}": r for r in results}
    default = 0
    if st.session_state.get("selected_wf") in [r.workflow_id for r in results]:
        default = [r.workflow_id for r in results].index(st.session_state["selected_wf"])
    choice = st.selectbox("Workflow", list(labels), index=default, key=key)
    res = labels[choice]
    st.session_state["selected_wf"] = res.workflow_id
    return res


def status_badge(status: str) -> str:
    return badge(status.replace("_", " "), {"completed": "ok", "completed_below_threshold": "warn", "failed": "bad",
                                            "success": "ok", "fallback": "warn"}.get(status, "info"))


# ---------------------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("### 🚀 Startup Accelerator AI")
    st.caption("Multi-Agent Workflow Planner")
    page = st.radio("Navigate", PAGES, label_visibility="collapsed")
    st.divider()
    mode = "OFFLINE DEMO (no live LLM)" if SETTINGS.llm_provider == "offline" else f"{SETTINGS.llm_provider} LLM"
    st.markdown(f"**LLM mode:** {mode}")
    st.markdown(f"**Quality threshold:** {SETTINGS.quality_threshold}  \n**Max refinements:** {SETTINGS.max_refinements}")
    st.caption("Author: Syed Omar Zarir")

hero("Startup Accelerator AI - Multi-Agent Workflow Planner",
     "Research Agent → Funding Advisor → Pitch Coach → Quality Review, with shared memory and a feedback loop")

# ---------------------------------------------------------------------------- 1. dashboard
if page == "Dashboard":
    results = load_results(SETTINGS)
    events = load_events(logs_dir=SETTINGS.logs_dir)
    decks = [r for r in results if r.final_deck]
    c = st.columns(4)
    kpi(c[0], "Total workflows executed", len(results))
    kpi(c[1], "Startups analysed", len({r.startup.startup_id for r in results}))
    kpi(c[2], "Completed pitch decks", len(decks))
    kpi(c[3], "Failed workflows", sum(r.status == "failed" for r in results))
    st.write("")
    left, right = st.columns([1.1, 1])
    with left:
        st.subheader("Agent execution status")
        st.dataframe(tv.agent_metrics(events), width="stretch", hide_index=True)
        if results:
            st.plotly_chart(tv.metrics_bar(events), width="stretch")
    with right:
        st.subheader("Latest workflow activity")
        wfs = list_workflows(SETTINGS.logs_dir)[:8]
        if wfs:
            df = pd.DataFrame(wfs)[["startup_name", "workflow_id", "status", "final_score", "refinements", "started_at"]]
            st.dataframe(df, width="stretch", hide_index=True)
        else:
            st.info("No activity yet. Create a startup profile and run the workflow.")
        if results:
            last = results[0]
            if last.versions:
                st.plotly_chart(tv.score_progression(load_events(last.workflow_id, logs_dir=SETTINGS.logs_dir)),
                                width="stretch")
    if events:
        st.subheader("Recent events")
        st.dataframe(tv.event_table(events[-12:][::-1]), width="stretch", hide_index=True)

# ---------------------------------------------------------------------------- 2. create profile
elif page == "Create Startup Profile":
    st.subheader("Create startup profile")
    sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
    if st.button("Load sample startup (KrishiLink)"):
        st.session_state["form"] = sample
    f = st.session_state.get("form", {})
    stages = [s.value for s in Stage]
    with st.form("profile_form"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Startup name", f.get("name", ""))
        industry = c2.text_input("Startup industry", f.get("industry", ""), help="e.g. fintech, healthtech, agritech")
        description = st.text_area("Business description", f.get("description", ""), height=90)
        problem = st.text_area("Problem being solved", f.get("problem", ""), height=80)
        solution = st.text_area("Proposed solution", f.get("solution", ""), height=80)
        c3, c4 = st.columns(2)
        audience = c3.text_input("Target audience", f.get("target_audience", ""))
        location = c4.text_input("Geographic location", f.get("location", ""))
        model = st.text_input("Business model", f.get("business_model", ""))
        c5, c6 = st.columns(2)
        stage = c5.selectbox("Current development stage", stages, index=stages.index(f.get("stage", "Idea")))
        funding = c6.number_input("Estimated funding requirement (USD)", min_value=0.0,
                                  value=float(f.get("funding_requirement_usd", 100000)), step=10000.0)
        submitted = st.form_submit_button("🚀 Validate and run multi-agent workflow", type="primary")
    if submitted:
        try:
            profile = StartupProfile(name=name, industry=industry, description=description, problem=problem,
                                     solution=solution, target_audience=audience, location=location,
                                     business_model=model, stage=Stage(stage), funding_requirement_usd=funding)
        except ValidationError as exc:
            st.error("Please fix the following input problems:")
            for e in exc.errors():
                st.write(f"- **{'.'.join(map(str, e['loc']))}**: {e['msg']}")
        else:
            st.session_state["form"] = json.loads(profile.model_dump_json())
            try:
                orch = WorkflowOrchestrator(memory=get_memory())
            except Exception as exc:  # noqa: BLE001
                st.error(f"Could not start the workflow: {exc}")
            else:
                with st.status("Running multi-agent workflow…", expanded=True) as status:
                    result = orch.run(profile, on_progress=lambda m: st.write(f"▶ {m}"))
                    status.update(label=f"Workflow {result.status}", state="complete" if result.status != "failed" else "error")
                st.session_state["selected_wf"] = result.workflow_id
                if result.status == "failed":
                    st.error("Workflow failed: " + "; ".join(result.errors))
                else:
                    st.success(f"Workflow {result.workflow_id} {result.status.replace('_', ' ')} - final quality score "
                               f"{result.final_review.overall}/100 after {result.refinement_count} refinement(s). "
                               "Open the other pages to inspect the results.")

# ---------------------------------------------------------------------------- 3. research
elif page == "Market Research":
    st.subheader("Research Agent output")
    r = pick_workflow("wf_research")
    if r and r.research:
        x = r.research
        st.markdown(status_badge("fallback" if "FALLBACK" in x.data_status else "success") + f" &nbsp; {x.data_status}",
                    unsafe_allow_html=True)
        st.markdown("#### Industry overview"); st.write(x.industry_overview)
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("#### Market trends"); st.markdown("\n".join(f"- {t}" for t in x.market_trends))
            st.markdown("#### Customer pain points"); st.markdown("\n".join(f"- {t}" for t in x.pain_points))
        with c2:
            st.markdown("#### Market opportunity"); st.write(x.market_opportunity)
            st.markdown("#### Target audience"); st.write(x.target_audience)
            st.markdown("#### Business opportunities"); st.markdown("\n".join(f"- {t}" for t in x.business_opportunities))
        st.markdown("#### Competitor analysis")
        st.dataframe(pd.DataFrame([c.model_dump() for c in x.competitors]), width="stretch", hide_index=True)
        st.markdown("#### Sources and limitations")
        if x.web_sources:
            st.dataframe(pd.DataFrame([{"title": w.title, "url": w.url, "retrieved": w.retrieved_at,
                                        "snippet": w.snippet[:160]} for w in x.web_sources]),
                         column_config={"url": st.column_config.LinkColumn("url")},
                         width="stretch", hide_index=True)
        else:
            st.markdown("\n".join(f"- {s}" for s in x.sources) or "_No external sources were used._")
        st.warning("\n".join(f"- {s}" for s in x.limitations))

# ---------------------------------------------------------------------------- 4. funding
elif page == "Funding Advisor":
    st.subheader("Funding Advisor output")
    r = pick_workflow("wf_funding")
    if r and r.funding:
        st.write(r.funding.funding_strategy)
        st.info("Verification status: 'catalog_unverified' = URL from a curated list, **not live-checked**; "
                "'illustrative' = a funder category, not a named programme. No funding amounts are stated because none were verified.")
        df = pd.DataFrame([{"Opportunity": o.name, "Organisation": o.organisation, "Category": o.category,
                            "Status": o.verification_status, "Official URL": o.url or "n/a"} for o in r.funding.opportunities])
        st.dataframe(df, width="stretch", hide_index=True,
                     column_config={"Official URL": st.column_config.LinkColumn("Official URL")})
        for o in r.funding.opportunities:
            with st.expander(f"{o.name} - {o.category}"):
                st.markdown(badge(o.verification_status, "warn" if o.verification_status != "verified" else "ok"),
                            unsafe_allow_html=True)
                st.write(f"**Eligibility:** {o.eligibility}")
                st.write(f"**Application process:** {o.application_process}")
                st.write(f"**Relevance:** {o.relevance}")
                st.write(f"**Verified on:** {o.verified_on or 'NOT VERIFIED'}  |  **Source:** {o.source}")

# ---------------------------------------------------------------------------- 5. pitch deck
elif page == "Pitch Deck Generator":
    st.subheader("Pitch Coach output and feedback loop")
    r = pick_workflow("wf_pitch")
    if r and r.versions:
        events = load_events(r.workflow_id, logs_dir=SETTINGS.logs_dir)
        fr = r.final_review
        c = st.columns(4)
        kpi(c[0], "Original score", r.original.review.overall)
        kpi(c[1], "Final score", fr.overall)
        kpi(c[2], "Refinements used", f"{r.refinement_count} / {SETTINGS.max_refinements}")
        kpi(c[3], "Result", "PASSED" if fr.passed else "BELOW THRESHOLD")
        t_final, t_orig, t_cmp, t_rev = st.tabs(["Final deck", "Original draft", "Original vs refined", "Quality review"])

        def show_deck(deck):
            st.markdown(f"**Value proposition:** {deck.value_proposition}")
            for s in deck.slides:
                with st.expander(f"Slide {s.number}: {s.title}"):
                    st.markdown("\n".join(f"- {k}" for k in s.key_points))
                    if s.speaker_notes:
                        st.caption(f"Speaker notes: {s.speaker_notes}")
            if deck.assumptions:
                st.markdown("**Assumptions**"); st.markdown("\n".join(f"- {a}" for a in deck.assumptions))
            if deck.missing_information:
                st.markdown("**Missing information the founder must provide**")
                st.markdown("\n".join(f"- {m}" for m in deck.missing_information))

        with t_final:
            show_deck(r.final_deck)
        with t_orig:
            show_deck(r.original.deck)
        with t_cmp:
            o, n = r.original, r.versions[-1]
            st.plotly_chart(tv.score_progression(events), width="stretch")
            rows = []
            for a, b in zip(o.deck.slides, n.deck.slides):
                rows.append({"Slide": f"{a.number}. {a.title}", "Points (original)": len(a.key_points),
                             "Points (refined)": len(b.key_points),
                             "Changed": "yes" if a.key_points != b.key_points else "no"})
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
            st.markdown("**Change log**"); st.markdown("\n".join(f"- {c}" for c in n.deck.change_log[:25]) or "n/a")
            sel = st.selectbox("Compare slide", [s.title for s in o.deck.slides])
            i = [s.title for s in o.deck.slides].index(sel)
            l, rr = st.columns(2)
            l.markdown("**Original**"); l.markdown("\n".join(f"- {k}" for k in o.deck.slides[i].key_points))
            rr.markdown("**Refined**"); rr.markdown("\n".join(f"- {k}" for k in n.deck.slides[i].key_points))
        with t_rev:
            for v in r.versions:
                st.markdown(f"#### {'Original draft' if v.attempt == 0 else f'After refinement {v.attempt}'} - "
                            f"score {v.review.overall}/100 {'✅' if v.review.passed else '❌'}")
                st.dataframe(pd.DataFrame([{"Criterion": k.replace('_', ' ').title(), "Score": v.review.criterion_scores[k],
                                            "Max": v.review.criterion_max[k]} for k in v.review.criterion_max]),
                             width="stretch", hide_index=True)
                if v.review.issues:
                    st.dataframe(pd.DataFrame([i.model_dump() for i in v.review.issues]), width="stretch", hide_index=True)
    elif r:
        st.warning("This workflow did not produce a pitch deck. See the Agent Activity Monitor for errors.")

# ---------------------------------------------------------------------------- 6. activity monitor
elif page == "Agent Activity Monitor":
    st.subheader("Agent activity (observable steps, handoffs and feedback)")
    r = pick_workflow("wf_activity")
    if r:
        ev = load_events(r.workflow_id, logs_dir=SETTINGS.logs_dir)
        types = sorted({e["event_type"] for e in ev})
        chosen = st.multiselect("Event types", types, default=types)
        st.dataframe(tv.event_table([e for e in ev if e["event_type"] in chosen]), width="stretch", hide_index=True)
        c1, c2 = st.columns(2)
        c1.plotly_chart(tv.agent_timeline(ev), width="stretch")
        c2.plotly_chart(tv.handoff_sankey(ev), width="stretch")
        st.markdown("#### Agent performance metrics")
        st.dataframe(tv.agent_metrics(ev), width="stretch", hide_index=True)
        with st.expander("Raw structured log (JSON lines for this workflow)"):
            st.json(ev[:60])
        st.caption("Only observable inputs, outputs, handoffs and review feedback are logged - not private reasoning.")

# ---------------------------------------------------------------------------- 7. workflow visualisation
elif page == "Workflow Visualisation":
    st.subheader("How the agents arrived at the final output")
    r = pick_workflow("wf_viz")
    if r:
        ev = load_events(r.workflow_id, logs_dir=SETTINGS.logs_dir)
        st.plotly_chart(tv.workflow_flow_figure(ev), width="stretch")
        c1, c2 = st.columns(2)
        c1.plotly_chart(tv.score_progression(ev), width="stretch")
        c2.plotly_chart(tv.agent_timeline(ev), width="stretch")
        st.markdown("#### Narrated trace")
        for e in ev:
            t = e["event_type"]
            if t == "task_completed":
                st.markdown(f"- **{e['agent']}** finished `{e['task']}` in {e['duration_s']}s - {e['output_summary']}")
            elif t == "handoff":
                st.markdown(f"- 🔁 **Handoff** {e['from_agent']} → {e['to_agent']}: `{e['artifact']}` ({e['payload_summary']})")
            elif t == "feedback":
                st.markdown(f"- 🧪 **Review** attempt {e['attempt']}: score **{e['score']}** vs threshold {e['threshold']} → {e['decision']}")
            elif t == "memory_retrieval":
                st.markdown(f"- 🧠 **Memory retrieval** for '{e['query']}' → {e['returned']} chunk(s)")
            elif t == "task_failed":
                st.markdown(f"- ⚠️ **Failure** {e['agent']} / {e['task']}: {e['error']}")
        with st.expander("Mermaid source of the workflow"):
            st.code(tv.workflow_diagram_mermaid(), language="mermaid")

# ---------------------------------------------------------------------------- 8. memory
elif page == "Memory Management":
    st.subheader("ChromaDB vector memory")
    mem = get_memory()
    stats = mem.stats()
    c = st.columns(4)
    kpi(c[0], "Stored chunks", stats["total_chunks"]); kpi(c[1], "Startups in memory", stats["startups"])
    kpi(c[2], "Embedding backend", stats["embedding_backend"]); kpi(c[3], "Doc types", len(stats["by_type"]))
    st.caption(f"Persistent store: `{stats['persist_dir']}`  |  chunks by type: {stats['by_type']}")
    startups = mem.list_startups()
    results = {r.startup.startup_id: r.startup.name for r in load_results(SETTINGS)}
    if not startups:
        st.info("Memory is empty. Run a workflow first.")
    else:
        options = {f"{results.get(k, 'unknown')} ({k}) - {v} chunks": k for k, v in startups.items()}
        sel = options[st.selectbox("Startup (memory is isolated per startup)", list(options))]
        q = st.text_input("Semantic search within this startup only", "funding programmes for early-stage farmers")
        if q:
            hits = mem.query(sel, q, n_results=5)
            for h in hits:
                m = h["metadata"]
                st.markdown(f"**{m['doc_type']}** · {m['title']} · score `{h['score']}`")
                st.caption(h["text"][:420])
        with st.expander("All stored chunks for this startup"):
            rows = mem.get_all(sel)
            st.dataframe(pd.DataFrame([{"type": r["metadata"]["doc_type"], "workflow": r["metadata"]["workflow_id"],
                                        "chunk": r["metadata"]["chunk_index"], "text": r["text"][:140]} for r in rows]),
                         width="stretch", hide_index=True)
        st.divider()
        if st.button("🗑️ Delete this startup's memory", type="secondary"):
            n = mem.delete_startup(sel)
            st.success(f"Deleted {n} chunk(s). Other startups were not affected.")
            st.rerun()

# ---------------------------------------------------------------------------- 9. reports
elif page == "Reports and Downloads":
    st.subheader("Export reports")
    r = pick_workflow("wf_reports")
    if r:
        events = load_events(r.workflow_id, logs_dir=SETTINGS.logs_dir)
        for key, label in REPORT_TYPES.items():
            c1, c2, c3 = st.columns([3, 1, 1])
            c1.markdown(f"**{label}**")
            try:
                c2.download_button("PDF", generate_pdf(key, r, events), file_name=f"{r.startup.name}_{key}.pdf",
                                   mime="application/pdf", key=f"pdf_{key}")
                c3.download_button("DOCX", generate_docx(key, r, events), file_name=f"{r.startup.name}_{key}.docx",
                                   mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                   key=f"docx_{key}")
            except Exception as exc:  # noqa: BLE001
                c2.error(f"Export failed: {exc}")
        st.download_button("Raw workflow result (JSON)", r.model_dump_json(indent=2), file_name=f"{r.workflow_id}.json",
                           mime="application/json")

# ---------------------------------------------------------------------------- 10. about
else:
    st.subheader("About this project")
    st.markdown("""
**Course-end project:** Multi-Agent Workflow Planner for a Startup Accelerator
**Author:** Syed Omar Zarir · omar.zarir@gmail.com · Programme: Dev Tools & Product Readiness

**Framework:** CrewAI (role-based agents with task dependencies fit a sequential, review-driven pipeline).
**Memory:** ChromaDB with per-startup isolation. **Logging:** structured JSONL + Plotly visualisation (optional LangSmith).

| Agent | Responsibility |
|---|---|
| Research Agent | market analysis only |
| Funding Advisor | funding matching only (catalog-grounded) |
| Pitch Coach | 15-slide pitch outline + refinement |
| Quality Review Agent | rubric scoring and feedback |

**Honesty notes**
- In *offline demo mode* the LLM is a deterministic stand-in: there is no live market research.
- Funding URLs come from a curated catalog and are marked *catalog_unverified* - verify before use.
- The quality score measures structure, consistency and claim hygiene, not whether the business will succeed.
""")
    st.markdown("**Required slide structure:** " + " → ".join(REQUIRED_SLIDE_TITLES))
