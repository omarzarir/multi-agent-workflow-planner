# Final Project Report

**Project:** Multi-Agent Workflow Planner for a Startup Accelerator
**Author:** Syed Omar Zarir (omar.zarir@gmail.com) - Programme: Dev Tools & Product Readiness
**Framework:** CrewAI 1.15.54 · Streamlit 1.68.0 · ChromaDB 1.5.9 · Pydantic 2 · Plotly 7.2.0

---

## Phase 1 - Analysis

### Objectives
1. Define three role-based agents (Research, Funding, Pitch) with non-overlapping duties, plus a reviewer for quality control.
2. Orchestrate them so a startup domain becomes a complete pitch-deck outline through real output handoffs.
3. Add vector memory, a feedback loop and traceability (logging + visualisation).
4. Deliver a working script and UI, and a README explaining architecture, agents, coordination flow, challenges and trade-offs.

### Problem statement
Founders need market insight, funding guidance and a coherent pitch at once. The system automates a first pass of all three, collaboratively, and tells the founder honestly what is unknown.

### Functional requirements (all implemented unless noted)
| ID | Requirement | Where |
|---|---|---|
| F1 | Accept a startup profile or only an industry | `app.py`, `run_demo.py --industry` |
| F2 | Research Agent report (overview, opportunity, audience, competitors, pain points, opportunities, sources/limitations) | `agents/research_agent.py`, `tasks/research_task.py`, schema `ResearchReport` |
| F3 | Funding Advisor (name, organisation, eligibility, process, URL, relevance, verification date/source) | `agents/funding_agent.py`, `utils/funding_catalog.py` |
| F4 | Pitch Coach with the 15 required sections, missing-info list, value proposition | `agents/pitch_agent.py`, `schemas.REQUIRED_SLIDE_TITLES` |
| F5 | Sequential collaboration with task dependencies and shared context | `orchestration/workflow.py` (`Task(context=...)`, `SharedContext`) |
| F6 | ≥1 genuine feedback/refinement cycle, max 2 | `orchestration/feedback.py`, `workflow.py` |
| F7 | Validation before acceptance; graceful failure | schema parsing gate, retries, fallbacks |
| F8 | ChromaDB memory: profiles, research, funding, pitch; retrieval; isolation | `memory/` |
| F9 | Structured logging + visualisation | `monitoring/` |
| F10 | 10-page Streamlit app, sample profile | `app.py` |
| F11 | PDF and DOCX export of 5 reports | `reports/` |
| F12 | LangSmith integration (optional) | **not implemented** |

### Non-functional requirements
Affordable (offline mode costs nothing); reproducible tests (isolated temp data dir per test); honest outputs (no invented statistics, links or credentials); privacy (telemetry disabled, `.env` ignored, no secrets in repo); maintainable (typed schemas, one config module); responsive UI.

### Proposed technology stack and purpose
See README section 5. Architecture diagrams: `docs/architecture.md`. Roadmap below.

### Implementation roadmap (as executed)
1. Verify package versions → 2. Schemas, config, logging → 3. ChromaDB memory (isolation first) → 4. Agents/tasks + offline LLM → 5. Orchestrator, rubric, feedback loop → 6. Reports → 7. Streamlit UI → 8. Tests (found and fixed one real bug) → 9. Run end-to-end, capture screenshots → 10. Documentation and packaging.

---

## Traceability to the official assignment

| Assignment requirement | Evidence |
|---|---|
| ≥3 agents with defined roles, logically scoped, no overlap | README §7; each agent's backstory restricts scope |
| Select CrewAI/LangGraph/AutoGen and justify | CrewAI; `docs/workflow.md` "Why CrewAI" |
| Accept a domain/industry as input | `python run_demo.py --industry healthtech` (executed, completed) |
| Agents interact to generate a complete pitch-deck outline | 15-slide deck; `test_full_workflow_completes_with_feedback_loop` |
| Share results sequentially / feedback-driven | `Task(context=...)`; `test_agents_exchange_real_outputs` |
| Feedback loops where agents refine from peer input | reviewer → Pitch Coach refine task; original 74.5 → refined 100.0 |
| Interaction logging, reasoning traceability, memory/context handoffs | `events.jsonl`: handoffs, memory events, feedback history; UI pages 6-7 |
| Visualise or narrate how agents arrived at the output | *Workflow Visualisation* page (flow, timeline, sankey, narrated trace) |
| Working demo + brief README with architecture, logic, flow, challenges | `run_demo.py`, `app.py`, `README.md` |

---

## Test results (actually executed)

Command: `python -m pytest -v` - environment: Linux, Python 3.13.18, pytest 9.2.0.
Result: **54 passed** (log in `docs/test_results.txt`).

| Area | Tests | Result |
|---|---|---|
| Individual agents (research honesty, funding catalog-only, 15 slides, reviewer) | `test_agents.py` | passed |
| Quality score calculation, bounds, weights; unsupported-claim detection | `test_agents.py` | passed |
| Invalid startup inputs (short name, zero/negative funding, bad stage) | `test_agents.py` | passed |
| Sequential communication and shared-context transfer | `test_workflow.py` | passed |
| Feedback loop; cap at exactly 2 refinements with a never-improving coach | `test_workflow.py` | passed |
| Logging captures handoffs, feedback, memory events | `test_workflow.py` | passed |
| Error handling: research failure → fallback; funding failure → fallback; pitch failure → `failed` without crash | `test_workflow.py` | passed |
| Memory store / retrieve / persist across instances / isolation / delete / dedupe | `test_memory.py` | passed |
| PDF and DOCX for all five report types | `test_workflow.py` | passed |
| Every Streamlit page renders; invalid form rejected; sample run via UI | `test_ui.py` (Streamlit `AppTest`) | passed |

**Not tested:** live LLM providers (no API key available), Windows 11, Python 3.11/3.12, the `EMBEDDING_BACKEND=default` MiniLM path (needs a model download), multi-user concurrency, large inputs.

### Bug found and fixed during testing
*Symptom:* with the Research Agent failing, the fallback report was stored but the Pitch Coach then failed ("required upstream output missing"). *Cause:* the failed Task had no output, so CrewAI had nothing to pass as context. *Fix:* `inject_output()` attaches the fallback result to the Task. *Proof:* `test_research_failure_degrades_gracefully`.

---

## Sample outputs (in `data/samples/outputs/` and `docs/sample_reports/`)
Startup profile, market research, funding recommendations, original and final pitch deck, both quality reviews, the agent execution log (JSON lines), and PDF/DOCX versions of all five reports for the KrishiLink sample.

## Honest limitations
1. **Offline mode is a simulation.** Research and pitch content is template-based from the founder's own text; there are no market statistics, no named competitors, no real research. Each output says so.
2. **The initial draft in offline mode is intentionally generic**, so the feedback loop can be demonstrated deterministically. The 74.5 → 100.0 improvement shows the loop mechanics work; it is not evidence that a real LLM's drafts would behave the same way.
3. **A score of 100 measures structure and claim hygiene**, not business viability. Many "unknowns" are correctly left as `[PLACEHOLDER]`s for the founder.
4. **Funding data is unverified.** URLs come from a curated list I could not live-check; eligibility and amounts are deliberately omitted. Every entry is marked `catalog_unverified` or `illustrative`, with no verification date.
5. **Timings in logs are tiny** (tens of milliseconds) because the offline LLM does no network calls; expect seconds to minutes with a real provider.
6. **LangSmith is not implemented.** Local logging is complete and independent.
7. Terminal screenshots are rendered images of real output, captured on Linux, not Windows.

## Future improvements
Live, cited research tools; verified and dated funding database; LangSmith tracing; named-competitor verification; parallel stages; PPTX export; multi-user storage and authentication.
