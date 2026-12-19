"""Task definition for the Funding Advisor (consumes the research task's output as context)."""
import json
from typing import List

from crewai import Agent, Task

from utils.helpers import schema_json
from models.schemas import FundingReport, StartupProfile
from utils.funding_catalog import shortlist


def build_funding_task(agent: Agent, profile: StartupProfile, context: List[Task], memory_block: str = "") -> Task:
    cands = json.dumps({"candidates": shortlist(profile)}, indent=2)
    description = f"""TASK_ID: funding
Using the startup profile and the research findings from the Research Agent (in context),
select funding opportunities and explain their relevance.

STARTUP PROFILE (JSON):
{profile.model_dump_json(indent=2)}

CANDIDATE PROGRAMMES (the ONLY programmes you may recommend; pre-matched from a curated catalog):
{cands}

{memory_block}

RULES:
- Use ONLY the candidate programmes above. Copy their URLs exactly; never invent links.
- Do NOT state funding amounts or eligibility rules that are not in the candidate data.
- Entries without a URL are ILLUSTRATIVE (verification_status = "illustrative"). Others are "catalog_unverified".
- Explain relevance using the startup's stage, location, industry and the research findings.

Return ONLY one JSON object matching this schema:
{schema_json(FundingReport)}
"""
    return Task(description=description, expected_output="A JSON object matching the FundingReport schema.",
                agent=agent, context=context)
