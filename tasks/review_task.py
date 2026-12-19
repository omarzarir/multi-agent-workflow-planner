"""Task definition for the Quality Review Agent."""
from typing import List

from crewai import Agent, Task

from utils.helpers import schema_json
from models.schemas import ReviewResult, StartupProfile


def build_review_task(agent: Agent, profile: StartupProfile, context: List[Task],
                      threshold: float, rubric_findings: str) -> Task:
    description = f"""TASK_ID: review
QUALITY_THRESHOLD: {threshold}
Review the research report, funding recommendations and the latest pitch deck (all in context).

STARTUP PROFILE (JSON):
{profile.model_dump_json(indent=2)}

AUTOMATED RUBRIC FINDINGS (deterministic; weights: research 20, market relevance 15, funding 15,
pitch structure 20, consistency 10, missing information 10, unsupported claims 10):
{rubric_findings}

Confirm or correct these findings, add specific actionable feedback per issue (cite slide numbers),
and return ONLY one JSON object matching this schema:
{schema_json(ReviewResult)}
"""
    return Task(description=description, expected_output="A JSON object matching the ReviewResult schema.",
                agent=agent, context=context)
