"""Structured, append-only JSONL logging for full workflow traceability.

Only *observable* facts are logged (inputs/outputs summaries, handoffs, scores, errors).
No private chain-of-thought is captured or displayed.
"""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from utils.config import get_settings
from utils.helpers import now_iso, truncate

EVENT_TYPES = (
    "workflow_started", "task_started", "task_completed", "task_failed",
    "handoff", "feedback", "memory_store", "memory_retrieval",
    "web_search", "error", "workflow_completed",
)

_lock = threading.Lock()


def events_path(logs_dir: Optional[Path] = None) -> Path:
    return (logs_dir or get_settings().logs_dir) / "events.jsonl"


def get_app_logger(logs_dir: Optional[Path] = None) -> logging.Logger:
    """Python `logging` logger writing human-readable lines to app.log + console."""
    logger = logging.getLogger("startup_accelerator")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        logger.addHandler(sh)
        d = logs_dir or get_settings().logs_dir
        d.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(d / "app.log", encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    return logger


class WorkflowLogger:
    """Writes one JSON object per line; one logger instance per workflow execution."""

    def __init__(self, workflow_id: str, startup_id: str, startup_name: str = "",
                 logs_dir: Optional[Path] = None):
        self.workflow_id = workflow_id
        self.startup_id = startup_id
        self.startup_name = startup_name
        self.path = events_path(logs_dir)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.app_log = get_app_logger(logs_dir)
        self._langsmith = _langsmith_enabled()

    def event(self, event_type: str, **fields: Any) -> Dict[str, Any]:
        if event_type not in EVENT_TYPES:
            raise ValueError(f"Unknown event type: {event_type}")
        rec = {
            "timestamp": now_iso(),
            "workflow_id": self.workflow_id,
            "startup_id": self.startup_id,
            "event_type": event_type,
            **fields,
        }
        with _lock, self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        self.app_log.info("[%s] %s %s", self.workflow_id, event_type,
                          truncate({k: v for k, v in fields.items()}, 200))
        return rec

    # -- typed helpers ---------------------------------------------------------
    def workflow_started(self, provider: str, threshold: float, max_refinements: int):
        return self.event("workflow_started", startup_name=self.startup_name,
                          llm_provider=provider, quality_threshold=threshold,
                          max_refinements=max_refinements, langsmith_env_detected=self._langsmith)

    def task_started(self, agent: str, task: str, input_summary: str):
        return self.event("task_started", agent=agent, task=task,
                          input_summary=truncate(input_summary), status="running")

    def task_completed(self, agent: str, task: str, input_summary: str, output_summary: str,
                       started_at: str, ended_at: str, duration_s: float, status: str = "success"):
        return self.event("task_completed", agent=agent, task=task,
                          input_summary=truncate(input_summary),
                          output_summary=truncate(output_summary, 400),
                          started_at=started_at, ended_at=ended_at,
                          duration_s=round(duration_s, 3), status=status)

    def task_failed(self, agent: str, task: str, error: str, attempt: int):
        return self.event("task_failed", agent=agent, task=task, status="failed",
                          error=truncate(error, 500), attempt=attempt)

    def handoff(self, from_agent: str, to_agent: str, payload_summary: str, artifact: str):
        return self.event("handoff", from_agent=from_agent, to_agent=to_agent,
                          artifact=artifact, payload_summary=truncate(payload_summary, 300))

    def feedback(self, attempt: int, score: float, threshold: float, passed: bool,
                 issues: List[str], decision: str):
        return self.event("feedback", attempt=attempt, score=round(score, 1),
                          threshold=threshold, passed=passed,
                          issues=[truncate(i, 200) for i in issues[:12]], decision=decision)

    def memory_store(self, doc_type: str, chunks: int):
        return self.event("memory_store", doc_type=doc_type, chunks=chunks)

    def memory_retrieval(self, query: str, requested: int, returned: int, doc_types: List[str]):
        return self.event("memory_retrieval", query=truncate(query, 160), requested=requested,
                          returned=returned, doc_types=doc_types)

    def error(self, where: str, error: str):
        return self.event("error", where=where, error=truncate(error, 500))

    def workflow_completed(self, status: str, final_score: Optional[float], refinements: int):
        return self.event("workflow_completed", status=status, final_score=final_score,
                          refinements=refinements)


def _langsmith_enabled() -> bool:
    """Optional LangSmith: only active when the user sets the standard env vars + key."""
    import os
    return os.getenv("LANGSMITH_TRACING", "").lower() == "true" and bool(os.getenv("LANGSMITH_API_KEY"))


# ---- reading --------------------------------------------------------------------
def load_events(workflow_id: Optional[str] = None, startup_id: Optional[str] = None,
                logs_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    p = events_path(logs_dir)
    if not p.exists():
        return []
    out: List[Dict[str, Any]] = []
    with p.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue  # tolerate a truncated last line
            if workflow_id and rec.get("workflow_id") != workflow_id:
                continue
            if startup_id and rec.get("startup_id") != startup_id:
                continue
            out.append(rec)
    return out


def list_workflows(logs_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Summaries of every workflow found in the log, newest first."""
    wf: Dict[str, Dict[str, Any]] = {}
    for e in load_events(logs_dir=logs_dir):
        w = wf.setdefault(e["workflow_id"], {
            "workflow_id": e["workflow_id"], "startup_id": e.get("startup_id"),
            "startup_name": "", "started_at": e["timestamp"], "status": "running",
            "final_score": None, "refinements": 0})
        if e["event_type"] == "workflow_started":
            w["startup_name"] = e.get("startup_name", "")
        if e["event_type"] == "workflow_completed":
            w["status"] = e.get("status")
            w["final_score"] = e.get("final_score")
            w["refinements"] = e.get("refinements", 0)
            w["ended_at"] = e["timestamp"]
    return sorted(wf.values(), key=lambda w: w["started_at"], reverse=True)
