"""Task definition for the Research Agent."""
from crewai import Agent, Task

from utils.helpers import schema_json
from typing import List
from models.schemas import ResearchReport, StartupProfile, WebSource
from utils.web_search import format_for_prompt


def build_research_task(agent: Agent, profile: StartupProfile, memory_block: str = "",
                        web_sources: List[WebSource] | None = None) -> Task:
    web_block = format_for_prompt(web_sources or [])
    description = f"""TASK_ID: research
Analyse the startup below and produce a structured market research report.

STARTUP PROFILE (JSON):
{profile.model_dump_json(indent=2)}

{memory_block}

{web_block}

RULES:
- Do NOT invent market statistics, market sizes, growth rates or competitor facts.
- If you have no source for something, say so in `limitations`. List what you relied on in `sources`.
- If WEB SEARCH RESULTS are given: base market statements ONLY on those snippets, put the URLs you used in `sources`,
  and never output a URL that is not in the list. Numbers (market size, growth) may be stated only if they appear in a snippet.
  Mark a competitor verified=true only if it is named in a snippet.
- Competitors you cannot verify must have verified=false.
- Scope: market research only (no funding advice, no pitch writing).

Return ONLY one JSON object matching this schema:
{schema_json(ResearchReport)}
"""
    return Task(description=description, expected_output="A JSON object matching the ResearchReport schema.",
                agent=agent)
