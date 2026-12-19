# Architecture

All diagrams are Mermaid (GitHub renders them natively). Each one is followed by a plain-language explanation.

## 1. High-level architecture

```mermaid
flowchart LR
    U([Founder]) --> UI[Streamlit front end<br/>app.py - 10 pages]
    UI --> ORCH[Workflow Orchestrator<br/>orchestration/workflow.py]
    ORCH --> CREW[CrewAI stage runner<br/>orchestration/crew.py]
    CREW --> A1[Research Agent]
    CREW --> A2[Funding Advisor]
    CREW --> A3[Pitch Coach]
    CREW --> A4[Quality Review Agent]
    A1 & A2 & A3 & A4 --> LLM{{LLM<br/>offline demo or real provider}}
    ORCH <--> MEM[(ChromaDB<br/>vector memory)]
    ORCH --> LOG[Structured logging<br/>events.jsonl + app.log]
    ORCH --> RES[(Workflow results<br/>data/workflows/*.json)]
    LOG --> VIZ[Plotly trace visualiser]
    RES --> REP[Report generator<br/>PDF + DOCX]
    VIZ --> UI
    REP --> UI
    FC[(Funding catalog<br/>data/funding_catalog.json)] --> A2
```

**Explanation.** The founder only talks to the Streamlit UI. The UI calls one object, the *Workflow Orchestrator*, which owns the whole run. The orchestrator uses CrewAI to run each agent, writes every observable event to the structured log, stores each artefact in ChromaDB, and saves the final result as JSON. The visualiser and the report generator read from the log and the saved results, never from the agents directly, so they work even after the app restarts. The funding catalog is a curated file that constrains what the Funding Advisor may recommend.

## 2. Agent interaction diagram

```mermaid
flowchart TD
    P[StartupProfile] --> R[Research Agent]
    R -- ResearchReport --> F[Funding Advisor]
    P --> F
    CAT[Catalog shortlist] --> F
    R -- ResearchReport --> PC[Pitch Coach]
    F -- FundingReport --> PC
    PC -- PitchDeck vN --> Q[Quality Review Agent]
    R -- ResearchReport --> Q
    F -- FundingReport --> Q
    Q -- ReviewResult: score and issues --> PC
    Q -- accepted deck --> OUT[Final deck]
```

**Explanation.** Arrows are *real data handoffs*: CrewAI `Task(context=[...])` passes the upstream agent's actual output text into the downstream prompt. The Pitch Coach receives both the research and the funding output. The Reviewer sees everything and sends a structured `ReviewResult` back to the Pitch Coach when the quality score is below the threshold.

## 3. Sequential workflow diagram

```mermaid
sequenceDiagram
    participant F as Founder / UI
    participant O as Orchestrator
    participant M as ChromaDB
    participant R as Research Agent
    participant D as Funding Advisor
    participant P as Pitch Coach
    participant Q as Quality Review Agent
    F->>O: StartupProfile (validated by Pydantic)
    O->>M: retrieve prior memory (this startup only)
    O->>M: store profile
    O->>R: task market_research
    R-->>O: ResearchReport
    O->>M: store research
    O->>D: task funding (context = research)
    D-->>O: FundingReport
    O->>M: store funding
    O->>P: task pitch_draft (context = research + funding)
    P-->>O: PitchDeck v1
    loop until score >= threshold or 2 refinements
        O->>Q: task review (rubric findings + context)
        Q-->>O: ReviewResult
        alt score below threshold and refinements < 2
            O->>P: task pitch_refine (context + review)
            P-->>O: PitchDeck v+1
        end
    end
    O->>M: store final deck + review
    O-->>F: WorkflowResult (final deck, all versions, logs)
```

**Explanation.** One run is a fixed sequence of five to eight tasks. Memory is read before the first agent runs (to reuse prior sessions of the *same* startup) and written after every stage. The review loop is the only part with a variable length, and it is capped at two refinements.

## 4. Data flow diagram

```mermaid
flowchart LR
    IN[Founder form] -->|validate| PROF[StartupProfile]
    PROF -->|JSON in prompt| T1[Research task]
    T1 -->|ResearchReport JSON| T2[Funding task]
    CAT[(funding_catalog.json)] -->|shortlist JSON| T2
    T2 -->|FundingReport JSON| T3[Pitch task]
    T1 -->|ResearchReport JSON| T3
    T3 -->|PitchDeck JSON| SC[Rubric scorer<br/>feedback.py]
    SC -->|ReviewResult JSON| T4[Review task]
    T4 -->|authoritative ReviewResult| DEC{score >= threshold?}
    DEC -- no --> T5[Refine task] -->|PitchDeck v+1| SC
    DEC -- yes --> FIN[Final deck]
    T1 & T2 & T3 & FIN -->|text chunks| CH[(ChromaDB)]
    T1 & T2 & T3 & T4 & T5 -->|events| EV[(events.jsonl)]
    FIN --> JS[(workflows/*.json)]
    JS --> PDF[PDF / DOCX reports]
    EV --> PLOT[Plotly charts]
```

**Explanation.** Every box-to-box arrow is a typed Pydantic object serialised as JSON. If an agent returns something that does not validate against its schema, the stage is retried once and then degraded (fallback) or failed.

## 5. Memory architecture

```mermaid
flowchart TD
    subgraph Write path
        A[Artefact text] --> CK[Paragraph-aware chunking<br/>600 chars, 100 overlap]
        CK --> EM[Embedding function<br/>hash (default) or MiniLM]
        EM --> UP[upsert into collection startup_memory]
    end
    subgraph Metadata on every chunk
        MD[startup_id, workflow_id, doc_type,<br/>title, chunk_index, created_at]
    end
    UP --- MD
    subgraph Read path
        Q[query text + startup_id] --> W[where startup_id == X<br/>and optional doc_type filter]
        W --> VS[cosine vector search]
        VS --> DD[de-duplicate re-run chunks]
        DD --> CB[RETRIEVED MEMORY block in task prompt]
    end
    UP --> PD[(PersistentClient<br/>data/chroma)]
    PD --> VS
```

**Explanation.** *Embedding:* by default a deterministic hashing embedding (word unigrams and bigrams, 384 dimensions, L2-normalised) so the project works offline with no download. It matches on shared vocabulary, not deep meaning. Setting `EMBEDDING_BACKEND=default` switches to ChromaDB's ONNX MiniLM model for real semantic similarity (downloads about 80 MB once). *Chunking:* paragraphs are packed into ~600-character windows with 100 characters of overlap on a word boundary. *Metadata:* every chunk carries the startup id, workflow id, document type, title, chunk index and timestamp. *Retrieval:* every query is filtered with `startup_id == X`; the API refuses calls without a startup id, which is what prevents one startup's data leaking into another's session. *Persistence:* `chromadb.PersistentClient` stores everything under `data/chroma`, so memory survives restarts.

## 6. Feedback loop diagram

```mermaid
stateDiagram-v2
    [*] --> Draft: Pitch Coach writes deck v1
    Draft --> Review: Quality Review Agent scores it
    Review --> Accepted: score >= threshold (80)
    Review --> Refine: score < 80 and refinements < 2
    Refine --> Review: deck v+1 (reviewer issues applied)
    Review --> BelowThreshold: score < 80 and 2 refinements used
    Accepted --> [*]
    BelowThreshold --> [*]: best version kept, flagged to the founder
```

**Explanation.** The decision rule is a single pure function (`needs_refinement` in `orchestration/feedback.py`) so it is easy to test. The hard cap of two refinements prevents infinite loops; if the cap is hit, the best-scoring version is delivered and the status becomes `completed_below_threshold`, so the founder is told honestly that the deck did not meet the bar.

## Quality scoring methodology

| Criterion | Weight | What earns the points |
|---|---|---|
| Research completeness | 20 | 9 required items present (overview, opportunity, audience, ≥3 trends, ≥3 competitors, ≥3 pain points, ≥3 opportunities, sources, limitations) |
| Market relevance | 15 | the research vocabulary covers the startup's own problem/audience/industry words |
| Funding suitability | 15 | ≥3 options (6), URL or *illustrative* flag (3), eligibility + process text (3), ≥3 categories (3) |
| Pitch structure | 20 | all 15 required slides in order (10), ≥3 key points per slide (8), value proposition (2) |
| Information consistency | 10 | funding ask matches the profile (4), startup name on cover (2), industry referenced (2), funding mentioned (2) |
| Missing information | 10 | unknowns listed (4), ≥3 assumptions (3), `[PLACEHOLDER]`/`[ASSUMPTION]` on team and financial slides (3) |
| Unsupported claims | 10 | −2.5 per unsourced statistic, money figure or superlative |

The number is computed in Python so it is reproducible and auditable. The LLM reviewer adds qualitative commentary but does not set the score. **The score measures structure, consistency and claim hygiene; it does not measure whether the business will succeed.**
