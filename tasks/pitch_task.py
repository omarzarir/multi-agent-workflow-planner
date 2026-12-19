"""Task definitions for the Pitch Coach: initial draft and refinement."""
from typing import List

from crewai import Agent, Task

from utils.helpers import schema_json
from models.schemas import REQUIRED_SLIDE_TITLES, PitchDeck, ReviewResult, StartupProfile

_SLIDES = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(REQUIRED_SLIDE_TITLES))
_RULES = """RULES:
- Never fabricate financial performance, traction or founder credentials.
- Unknown facts must appear as [PLACEHOLDER: ...]; guesses as [ASSUMPTION: ...].
- Do not use unsourced statistics, money figures or superlatives (e.g. 'market leader', 'fast-growing').
- Populate `assumptions` (>=3) and `missing_information` (team, financials, traction, market size...).
- Every slide needs at least 3 key points. The funding ask must be consistent across slides."""


def build_pitch_task(agent: Agent, profile: StartupProfile, context: List[Task], memory_block: str = "") -> Task:
    description = f"""TASK_ID: pitch_draft
Create the initial investor pitch deck outline using the research findings and funding
recommendations in context.

STARTUP PROFILE (JSON):
{profile.model_dump_json(indent=2)}

REQUIRED SLIDES, in this exact order:
{_SLIDES}

{memory_block}

{_RULES}

Return ONLY one JSON object matching this schema:
{schema_json(PitchDeck)}
"""
    return Task(description=description, expected_output="A JSON object matching the PitchDeck schema.",
                agent=agent, context=context)


def build_refine_task(agent: Agent, profile: StartupProfile, context: List[Task],
                      review: ReviewResult, attempt: int) -> Task:
    description = f"""TASK_ID: pitch_refine
REFINEMENT_ATTEMPT: {attempt}
Revise the previous pitch deck (in context) to resolve every issue in the reviewer feedback below.
Increase `version` by 1, keep the 15 required slides in order, and record what you changed in `change_log`.

STARTUP PROFILE (JSON):
{profile.model_dump_json(indent=2)}

REVIEWER FEEDBACK (JSON):
{review.model_dump_json(indent=2)}

{_RULES}

Return ONLY one JSON object matching this schema:
{schema_json(PitchDeck)}
"""
    return Task(description=description, expected_output="A JSON object matching the PitchDeck schema.",
                agent=agent, context=context)
