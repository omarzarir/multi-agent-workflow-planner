"""CrewAI execution helper: runs one agent/task as a Crew stage with retries, logging and handoffs.

Why one Crew per stage? CrewAI Tasks still declare real dependencies through ``context=[...]`` and
receive the previous agent's ACTUAL output text. Running stages as separate sequential crews lets
the orchestrator (a) log precise start/end times per task, (b) retry or degrade a single stage
without losing earlier work, and (c) insert the review/refinement loop between stages.
"""
from __future__ import annotations

import time
from typing import Callable, Optional, Type, TypeVar

from crewai import Agent, Crew, Process, Task
from crewai.tasks.task_output import TaskOutput
from pydantic import BaseModel

from models.schemas import StageRecord
from monitoring.logger import WorkflowLogger
from utils.helpers import now_iso, parse_model, truncate

T = TypeVar("T", bound=BaseModel)


class StageError(RuntimeError):
    """Raised when a stage failed after all attempts."""


def run_stage(*, agent: Agent, task: Task, model: Type[T], logger: WorkflowLogger, agent_name: str,
              task_name: str, input_summary: str, max_attempts: int = 2,
              on_progress: Optional[Callable[[str], None]] = None) -> tuple[T, StageRecord]:
    last_err = ""
    for attempt in range(1, max_attempts + 1):
        started = now_iso()
        t0 = time.perf_counter()
        logger.task_started(agent_name, task_name, input_summary)
        if on_progress:
            on_progress(f"{agent_name}: {task_name} (attempt {attempt})")
        try:
            crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
            result = crew.kickoff()
            parsed = parse_model(result.raw, model)  # validation gate: output must match the schema
            dur = time.perf_counter() - t0
            ended = now_iso()
            summary = _summarise(parsed)
            logger.task_completed(agent_name, task_name, input_summary, summary, started, ended, dur)
            return parsed, StageRecord(stage=task_name, agent=agent_name, status="success", started_at=started,
                                       ended_at=ended, duration_s=round(dur, 3), output_summary=summary)
        except Exception as exc:  # noqa: BLE001 - any agent/LLM/parse failure is handled here
            last_err = f"{type(exc).__name__}: {exc}"
            logger.task_failed(agent_name, task_name, last_err, attempt)
            logger.error(f"{agent_name}/{task_name}", last_err)
    raise StageError(f"{agent_name} / {task_name} failed after {max_attempts} attempts: {truncate(last_err, 300)}")


def _summarise(obj: BaseModel) -> str:
    d = obj.model_dump()
    if "slides" in d:
        return f"PitchDeck v{d.get('version')}: {len(d['slides'])} slides, {len(d.get('assumptions', []))} assumptions, " \
               f"{len(d.get('missing_information', []))} missing-info items"
    if "opportunities" in d:
        return f"FundingReport: {len(d['opportunities'])} opportunities ({', '.join(o['name'] for o in d['opportunities'][:3])}...)"
    if "industry_overview" in d:
        return (f"ResearchReport: {len(d.get('market_trends', []))} trends, {len(d.get('competitors', []))} competitors, "
                f"{len(d.get('pain_points', []))} pain points, {len(d.get('limitations', []))} limitations")
    if "criterion_scores" in d:
        return f"ReviewResult: score {d.get('overall')} / threshold {d.get('threshold')}, {len(d.get('issues', []))} issues"
    return truncate(d)


def inject_output(task: Task, agent: Agent, obj: BaseModel) -> None:
    """Attach a (fallback) result to a task that never produced output, so downstream
    tasks that list it in ``context=[...]`` still receive it."""
    task.output = TaskOutput(description=task.description[:200], raw=obj.model_dump_json(indent=2),
                             agent=agent.role)
