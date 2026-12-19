# Orchestration logic

## Why CrewAI

The assignment allows CrewAI, LangGraph or AutoGen. CrewAI was chosen because this system is **role-based and mostly sequential**: three named specialists, each with a goal and backstory, handing structured output to the next one. CrewAI's `Agent` / `Task(context=[...])` model maps directly to that. LangGraph is stronger for complex branching state machines and AutoGen for free-form multi-agent conversations; neither is needed here, and the feedback loop is small enough to express in plain Python around CrewAI tasks.

## How the collaboration works

1. **Founder input** is validated by `StartupProfile` (Pydantic). Invalid input never reaches an agent.
2. **Research Agent** produces a `ResearchReport` (JSON).
3. **Funding Advisor** runs a task whose `context=[research_task]`. CrewAI inserts the *actual research output* into its prompt. It may only recommend programmes from a pre-matched catalog shortlist.
4. **Pitch Coach** runs with `context=[research_task, funding_task]` and writes a 15-slide `PitchDeck`.
5. **Quality Review Agent** receives all three outputs. The orchestrator first computes the deterministic rubric, passes the findings into the review task, and uses the rubric number as the authoritative score.
6. If the score is below the threshold and fewer than two refinements were used, a **refine task** is created with `context=[research, funding, previous deck]` plus the reviewer's issue list. The new deck goes back to review.
7. The final deck is the last version if it passed; otherwise the best-scoring version, flagged `completed_below_threshold`.

## One Crew per stage (design trade-off)

Each stage runs as its own sequential `Crew`. Dependencies are still real (`context=`), but this lets the orchestrator log precise timestamps, retry a single stage, insert the review loop between stages, and degrade gracefully. The cost: CrewAI does not see the whole pipeline as one run. See "Challenges and trade-offs" in the README.

## Failure handling

| Failure | Behaviour |
|---|---|
| Agent output is not valid JSON / does not match the schema | stage retried once, both failures logged |
| Research Agent fails twice | fallback report built from founder inputs only, flagged `FALLBACK`, injected into the task context so later agents still receive it |
| Funding Advisor fails twice | fallback: deterministic catalog match, flagged `FALLBACK` |
| Pitch Coach (or Reviewer) fails twice | workflow ends with status `failed`; earlier outputs are preserved and shown |
| Missing API key for a real provider | clear `RuntimeError` message before any agent starts |
| Refinement never reaches the threshold | stops after 2 refinements, best version kept |

## Validation before acceptance

A deck is accepted only if (a) it parses against the `PitchDeck` schema, and (b) the rubric score meets the threshold. Otherwise it is refined or flagged. Unsupported claims (statistics, money figures, superlatives without a source or `[ASSUMPTION]` tag) are penalised by the rubric.

## What is logged (traceability)

Workflow id, agent name, task name, input summary, output summary, status, start/end timestamps, handoffs, feedback history (score, issues, decision), memory store and retrieval events, and errors. **No private chain-of-thought is captured or shown.**
