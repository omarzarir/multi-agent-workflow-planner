"""LLM factory: real providers via CrewAI's LLM class, plus an OFFLINE deterministic demo LLM.

The offline LLM subclasses CrewAI's BaseLLM, so CrewAI agents/tasks/crews run unchanged and
exchange real task outputs through task context. It reads the task prompt, finds the JSON
produced by earlier tasks (the handoffs) and generates the next stage's output from it.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

from crewai import LLM
from crewai.llms.base_llm import BaseLLM

from agents import offline_content as oc
from models.schemas import (FundingReport, PitchDeck, ResearchReport, ReviewResult, StartupProfile)
from orchestration.feedback import score_workflow
from utils.config import Settings, get_settings
from utils.helpers import extract_json_objects

PROVIDER_DEFAULT_MODEL = {
    "openai": "gpt-4o-mini",
    "gemini": "gemini/gemini-3.5-flash-lite",
    "anthropic": "anthropic/claude-3-5-haiku-latest",
    "groq": "groq/llama-3.1-8b-instant",
    "ollama": "ollama/llama3.1",
}
# Model names change frequently: override with LLM_MODEL in .env after checking provider docs.


def _pick(objs: List[dict], model) -> Optional[Any]:
    for o in objs:
        try:
            return model.model_validate(o)
        except Exception:  # noqa: BLE001
            continue
    return None


class OfflineDemoLLM(BaseLLM):
    """Deterministic stand-in LLM (no network, no API key). See agents/offline_content.py."""

    def __init__(self, **kwargs: Any):
        super().__init__(model="offline-demo", provider="offline", **kwargs)

    def supports_function_calling(self) -> bool:
        return False

    def supports_stop_words(self) -> bool:
        return False

    def get_context_window_size(self) -> int:
        return 128000

    def call(self, messages, tools=None, callbacks=None, available_functions=None,
             from_task=None, from_agent=None, response_model=None) -> str:
        text = messages if isinstance(messages, str) else "\n".join(
            m["content"] if isinstance(m.get("content"), str) else str(m.get("content")) for m in messages)
        task_id = self._task_id(text)
        objs = extract_json_objects(text)
        profile = _pick(objs, StartupProfile)
        if profile is None:
            raise ValueError("OfflineDemoLLM: startup profile JSON not found in the prompt")
        research = _pick(objs, ResearchReport)
        funding = _pick(objs, FundingReport)
        decks = [d for d in (PitchDeck.model_validate(o) for o in objs if "slides" in o and "value_proposition" in o)]
        review = _pick([o for o in objs if "criterion_scores" in o], ReviewResult)

        if task_id == "research":
            out = oc.make_research(profile, memory_note="RETRIEVED MEMORY" if "RETRIEVED MEMORY" in text else "")
        elif task_id == "funding":
            cands = next((o["candidates"] for o in objs if "candidates" in o), [])
            out = oc.make_funding(profile, cands)
        elif task_id == "pitch_draft":
            self._need(research, funding)
            out = oc.make_draft_deck(profile, research, funding)
        elif task_id == "pitch_refine":
            self._need(research, funding)
            if not decks or review is None:
                raise ValueError("OfflineDemoLLM: refinement needs the previous deck and review in context")
            attempt = int(self._field(text, "REFINEMENT_ATTEMPT", "1"))
            out = oc.refine_deck(decks[-1], review, profile, research, funding, attempt)
        elif task_id == "review":
            self._need(research, funding)
            if not decks:
                raise ValueError("OfflineDemoLLM: review needs a pitch deck in context")
            thr = float(self._field(text, "QUALITY_THRESHOLD", "80"))
            out = score_workflow(profile, research, funding, decks[-1], thr)
        else:
            raise ValueError(f"OfflineDemoLLM: unknown TASK_ID '{task_id}'")
        return json.dumps(out.model_dump(mode="json"), indent=2, ensure_ascii=False)

    async def acall(self, *a, **k):  # pragma: no cover
        return self.call(*a, **k)

    @staticmethod
    def _need(*objs):
        if any(o is None for o in objs):
            raise ValueError("OfflineDemoLLM: a required upstream output is missing from task context")

    @staticmethod
    def _task_id(text: str) -> str:
        m = re.search(r"TASK_ID:\s*([a-z_]+)", text)
        return m.group(1) if m else ""

    @staticmethod
    def _field(text: str, key: str, default: str) -> str:
        for line in text.splitlines():
            if line.strip().startswith(f"{key}:"):
                return line.split(":", 1)[1].strip()
        return default


def build_llm(settings: Optional[Settings] = None):
    s = settings or get_settings()
    if s.llm_provider == "offline":
        return OfflineDemoLLM()
    model = s.llm_model or PROVIDER_DEFAULT_MODEL[s.llm_provider]
    key_env = {"openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY", "anthropic": "ANTHROPIC_API_KEY",
               "groq": "GROQ_API_KEY"}.get(s.llm_provider)
    if key_env and not os.getenv(key_env):
        raise RuntimeError(f"{key_env} is not set. Add it to .env or switch LLM_PROVIDER=offline.")
    return LLM(model=model, temperature=s.llm_temperature)
