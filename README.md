# Multi-Agent Workflow Planner for a Startup Accelerator

A CrewAI-based multi-agent system that takes a startup profile (or just an industry) and produces a validated, investor-ready **pitch deck outline** through collaboration between a **Research Agent**, a **Funding Advisor**, a **Pitch Coach** and a **Quality Review Agent**, with ChromaDB memory, a feedback loop, structured traceability and a Streamlit dashboard.

> **Read this first - what is real and what is simulated.**
> The default `LLM_PROVIDER=offline` uses a *deterministic stand-in LLM* so the project runs with no API key and no cost. In that mode there is **no live market research** and the content is template-based from the founder's own profile. The full orchestration (CrewAI agents/tasks/context handoffs, ChromaDB memory, rubric scoring, feedback loop, logging, reports, UI) is real and tested. The real-LLM path (openai, gemini, anthropic, groq, ollama) is implemented; it has been run live with **Google Gemini (`gemini-3.5-flash-lite`) on Windows 11** together with live web search. The other providers are untested. Funding URLs come from a curated catalog and are not live-verified.

## 1. Project overview
Founders in an accelerator each get a team of role-based AI agents. The agents exchange real task outputs sequentially, a reviewer scores the result against a rubric, and the Pitch Coach refines the deck (maximum 2 refinements) until it passes.

## 2. Problem statement
Early-stage founders need market research, funding guidance and a coherent pitch, usually from separate, overworked mentors. The course-end brief asks for an orchestrated multi-agent workflow that turns a startup domain into a pitch deck outline, with logging and traceability.

## 3. Objectives
- Three clearly scoped agents (+ a reviewer) with non-overlapping duties.
- Sequential, context-passing collaboration and at least one genuine feedback loop.
- Vector memory with per-startup isolation.
- Interaction logging and a visual trace of how the output was produced.
- A working script *and* UI, plus a brief architecture README.

## 4. Features
| Feature | Status |
|---|---|
| Research, Funding, Pitch, Review agents (CrewAI) | Implemented |
| Task dependencies via `context=[...]`, per-stage retry and fallback | Implemented |
| Quality rubric (7 criteria, 100 pts) + feedback loop, max 2 refinements | Implemented |
| ChromaDB persistent memory, per-startup isolation, retrieval into prompts | Implemented |
| Structured JSONL logging + Python `logging` + Plotly visualisations | Implemented |
| Streamlit app, 10 pages, sample startup, validation | Implemented |
| PDF + DOCX export of 5 report types | Implemented |
| Real-LLM providers via CrewAI `LLM` | Implemented; run live with Gemini on Windows 11 (CLI score 95.0, UI score 97.5); other providers untested |
| LangSmith tracing | **Not implemented** (planned); local logging is complete on its own |
| Live web search (keyless `ddgs`) | Implemented and run live; backends are flaky and snippets are not fact-checked |
| Verified, dated funding database | **Not implemented** (planned); catalog URLs are not live-checked |

## 5. Technology stack
| Technology | Why it is used | Cost |
|---|---|---|
| Python 3.11-3.13 | language (tested on 3.12.10 on Windows 11 and 3.13 on Linux; CrewAI needs <3.14) | free |
| CrewAI 1.15.54 | role-based agents, tasks and context passing | free / open source |
| Streamlit 1.68.0 | fast dashboard UI | free |
| ChromaDB 1.5.9 | local persistent vector store | free |
| Pydantic 2 | validated data contracts between agents | free |
| Plotly 7.2.0 | interactive timeline / sankey / score charts | free |
| ReportLab, python-docx | PDF and DOCX export | free |
| `logging` + JSONL | traceability | free |
| Pytest | tests | free |
| LLM provider | **only needed for non-offline mode; paid API usage may apply** (some providers have free tiers - check current terms) | varies |

Versions were checked against PyPI on 2026-12-19 and pinned in `requirements.txt`.

## 6. System architecture
See [docs/architecture.md](docs/architecture.md) for six Mermaid diagrams with explanations (high-level, agent interaction, sequence, data flow, memory, feedback loop).

```mermaid
flowchart LR
    U([Founder]) --> UI[Streamlit UI] --> O[Orchestrator]
    O --> R[Research Agent] --> F[Funding Advisor] --> P[Pitch Coach] --> Q[Quality Review Agent]
    Q -- below threshold --> P
    Q -- accepted --> D[Final deck]
    O <--> M[(ChromaDB)]
    O --> L[(JSONL logs)] --> V[Plotly trace]
    D --> RP[PDF / DOCX]
```

## 7. Agent responsibilities
| Agent | Does | Must not |
|---|---|---|
| Research Agent | industry overview, trends, audience, pain points, competitor *categories*, opportunities, sources + limitations | give funding advice, write pitches, invent statistics |
| Funding Advisor | match the profile to programmes from a curated catalog; eligibility/process/URL/relevance/verification status | invent programmes, amounts, eligibility or links |
| Pitch Coach | 15-slide outline, value proposition, assumptions, missing-information list, refinements | fabricate financials, traction or credentials (uses `[PLACEHOLDER]` / `[ASSUMPTION]`) |
| Quality Review Agent | scores 7 criteria, lists issues by slide, drives the loop | change the deck itself |

## 8. Workflow explanation
Founder input â†’ Research â†’ Funding (context: research) â†’ Pitch draft (context: research + funding) â†’ Review â†’ [refine â†’ review]Ã—â‰¤2 â†’ validated final deck. Details: [docs/workflow.md](docs/workflow.md).

## 9. Feedback mechanism
After each draft, the rubric computes a score (weights: research 20, market relevance 15, funding 15, pitch structure 20, consistency 10, missing information 10, unsupported claims 10). Below the threshold (default 80) the review issues are sent back to the Pitch Coach as a refine task. After 2 refinements the loop stops and the best version is kept with status `completed_below_threshold`. The UI shows original vs refined decks.

In the bundled sample run the first draft scored **74.5**, was rejected, and the refined deck scored **100.0** after one refinement. *The 100 reflects structure, consistency and claim hygiene (unknown data is correctly marked as placeholders); it is not a statement about the startup's prospects.* In offline mode the first draft is deliberately a quick template-style pass so the loop can be exercised; with a real LLM the loop outcome is genuinely open.

## 10. Memory implementation
ChromaDB `PersistentClient` in `data/chroma`; collection `startup_memory`; chunks of ~600 chars with 100 overlap; metadata `startup_id, workflow_id, doc_type, title, chunk_index, created_at`; all queries filtered by `startup_id`. Default embedding is an offline hashing embedding (lexical match); set `EMBEDDING_BACKEND=default` for ChromaDB's MiniLM semantic embeddings. Startup ids are derived from name + industry + location, so re-running the same startup reuses its memory while other startups stay isolated.

## 11. Logging and monitoring
Every run appends structured events to `data/logs/events.jsonl` (workflow id, agent, task, input/output summaries, status, start/end timestamps, handoffs, feedback history, errors, memory events) and human-readable lines to `data/logs/app.log`. The *Agent Activity Monitor* and *Workflow Visualisation* pages draw timeline, sankey (handoffs), score-progression and narrated-trace views. Only observable steps are logged - no private chain-of-thought.

## 12. Installation instructions
Windows 11 step-by-step with verification and troubleshooting: **[docs/INSTALL_WINDOWS.md](docs/INSTALL_WINDOWS.md)**. Quick version (any OS):
```bash
python -m venv .venv
# Windows PowerShell:  .\.venv\Scripts\Activate.ps1      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
```

## 13. Configuration
All settings are environment variables in `.env` (see `.env.example`): `LLM_PROVIDER`, `LLM_MODEL`, provider API keys, `QUALITY_THRESHOLD` (80), `MAX_REFINEMENTS` (capped at 2), `EMBEDDING_BACKEND`, `DATA_DIR`.

## 14. Execution instructions
```bash
python run_demo.py                       # CLI demo with the bundled KrishiLink sample
python run_demo.py --industry fintech    # start from just a domain
streamlit run app.py                     # dashboard at http://localhost:8501
```

## 15. Screenshots
The four images below are real captures of the running app from the Linux build environment in **offline demo mode**. Real Windows 11 captures of the live Gemini run (profile form, completed workflow with score 97.5, CLI run, test runs) are in `docs/screenshots/win_*.png`; captures of the live result pages are not included yet. Full list with captions: [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md).

| | |
|---|---|
| ![Dashboard](docs/screenshots/16_dashboard_after_runs.png) | ![Workflow](docs/screenshots/15_workflow_visualisation_trace.png) |
| Dashboard after three workflow runs | Workflow visualisation and agent timeline |
| ![Feedback](docs/screenshots/12_feedback_original_vs_refined.png) | ![Memory](docs/screenshots/14_chromadb_memory_management.png) |
| Original vs refined deck (74.5 â†’ 100.0) | ChromaDB memory, searched per startup |

## 16. Testing
```bash
python -m pytest -v
```
**Actual results: 61 passed on Windows 11 (Python 3.12.10) and 61 passed on Linux (Python 3.13); the web-search tests use mocked results** (earlier 54-test log: [docs/test_results.txt](docs/test_results.txt)). Coverage: each agent, sequential communication, shared-context transfer, feedback loop and the 2-refinement cap, score calculation, memory store/retrieve/persist/isolate, error handling and fallbacks, invalid inputs, PDF/DOCX generation for all five report types, and every Streamlit page via Streamlit's `AppTest`. Not covered: LLM providers other than Gemini, Python 3.11, the MiniLM embedding path, real-browser automation, load/performance. A real-world report with Windows screenshots: docs/FINAL_REPORT_Syed_Omar_Zarir.pdf.

## 17. Challenges and trade-offs
- **One Crew per stage vs one big Crew:** per-stage crews give precise logs, retries and an insertable review loop, at the cost of not using CrewAI's single-run abstraction. Dependencies still use real `Task(context=...)`.
- **A bug found by testing:** when an agent failed and a fallback was used, downstream agents initially received no context. Fixed by injecting the fallback output into the failed task (`inject_output`); covered by tests.
- **Deterministic score vs LLM-judged score:** the number comes from a Python rubric so it is reproducible; the LLM reviewer only adds commentary. Trade-off: it checks structure and claim hygiene, not business truth.
- **Offline-first:** no key, no cost, reproducible tests - but no real research. Honest labelling is built into every output.
- **Hash embeddings vs semantic embeddings:** offline and fast, but lexical only. MiniLM is one setting away.
- **Funding data:** curated, intentionally contains no amounts or eligibility rules, because I could not verify them.

## 18. Future improvements
Live research tools (web search with citations), verified and dated funding database, LangSmith tracing, competitor verification, async/parallel stages, authentication and multi-user storage, richer financial-model template, PPTX export of the deck.

## 19. Author
**Syed Omar Zarir** - omar.zarir@gmail.com - Programme: Dev Tools & Product Readiness

---
### Repository structure
```
multi-agent-workflow-planner/
â”œâ”€â”€ app.py  run_demo.py  requirements.txt  .env.example  .gitignore  pytest.ini
â”œâ”€â”€ agents/         research_agent.py funding_agent.py pitch_agent.py review_agent.py llm.py offline_content.py
â”œâ”€â”€ tasks/          research_task.py funding_task.py pitch_task.py review_task.py
â”œâ”€â”€ orchestration/  crew.py workflow.py feedback.py
â”œâ”€â”€ memory/         vector_store.py retrieval.py
â”œâ”€â”€ monitoring/     logger.py trace_visualizer.py
â”œâ”€â”€ reports/        builder.py pdf_generator.py docx_generator.py
â”œâ”€â”€ models/         schemas.py
â”œâ”€â”€ utils/          config.py helpers.py funding_catalog.py
â”œâ”€â”€ tests/          test_agents.py test_workflow.py test_memory.py test_ui.py conftest.py
â”œâ”€â”€ docs/           architecture.md workflow.md INSTALL_WINDOWS.md FINAL_REPORT.md SCREENSHOTS.md GITHUB.md screenshots/
â””â”€â”€ data/           funding_catalog.json samples/ (profiles + sample outputs)
```
### Verification checklist
| Check | How |
|---|---|
| App starts | `streamlit run app.py` prints Local URL; page loads |
| Agents collaborate | `python run_demo.py` shows 4 handoffs and `Status: completed` |
| Feedback loop | original < 80, refined â‰¥ 80, "Refinements used 1 / 2" |
| Memory persists | restart the app: chunk count unchanged |
| Isolation | `pytest tests/test_memory.py -k isolation` |
| Reports | download PDF + DOCX from *Reports and Downloads* and open them |

## Live mode (real LLM + live web search)

Default runs are offline demos. For a live run create `.env` (copy `.env.example`) and set, for example:

```
LLM_PROVIDER=gemini
GEMINI_API_KEY=<your key - never commit this file>
LLM_MODEL=gemini/<model id from your provider's model list>
WEB_SEARCH=auto
```

Run `python check_setup.py` first: it tests the key (value never printed), one tiny LLM call and one web search.
With a live provider, `WEB_SEARCH=auto` makes the Research Agent receive search-engine results fetched **by code**
(keyless `ddgs` package). The report's `web_sources` are exactly what was retrieved; the LLM cannot add URLs, and a
competitor is marked `verified` only if a retrieved snippet names it. Snippets are not fact-checked: confirm figures at
the cited URLs. If search fails the workflow continues and the report says no sources were obtained.
**Status:** the search code is covered by mocked tests only; live search and live Gemini calls were run on Windows 11 (see the report in docs/). Search backends are unreliable (only `yahoo` returned usable links on the test machine). Quality scores measure structure and claim hygiene, not accuracy; the live run's reviewer still flagged an unsupported market-size claim.
