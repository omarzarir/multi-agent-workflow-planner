"""Pydantic data models shared by every layer of the system."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Stage(str, Enum):
    IDEA = "Idea"
    PROTOTYPE = "Prototype"
    MVP = "MVP"
    EARLY_REVENUE = "Early Revenue"
    GROWTH = "Growth"


class StartupProfile(BaseModel):
    """Founder input. Validated before any agent runs."""

    startup_id: str = ""  # auto-derived (stable) from name + industry + location when empty
    name: str = Field(min_length=2, max_length=80)
    industry: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=20, max_length=2000)
    problem: str = Field(min_length=10, max_length=1500)
    solution: str = Field(min_length=10, max_length=1500)
    target_audience: str = Field(min_length=3, max_length=500)
    location: str = Field(min_length=2, max_length=120)
    business_model: str = Field(min_length=3, max_length=500)
    stage: Stage = Stage.IDEA
    funding_requirement_usd: float = Field(gt=0, le=1_000_000_000)
    created_at: str = Field(default_factory=_utcnow)

    @model_validator(mode="before")
    @classmethod
    def _stable_id(cls, data):
        """Same startup (name+industry+location) -> same id, so memory continues across runs;
        different startups -> different ids, so memory never mixes."""
        if isinstance(data, dict) and not data.get("startup_id"):
            key = "|".join(str(data.get(k, "")).strip().lower() for k in ("name", "industry", "location"))
            data = {**data, "startup_id": "st_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]}
        return data

    @field_validator("name", "industry", "description", "problem", "solution",
                     "target_audience", "location", "business_model")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("must not be blank")
        return v


class Competitor(BaseModel):
    name: str
    category: str
    strengths: str = ""
    weaknesses: str = ""
    verified: bool = False  # True only if backed by a retrievable source


class WebSource(BaseModel):
    """One retrieved web search result. Populated by code, never by the LLM."""
    title: str
    url: str
    snippet: str = ""
    query: str = ""
    retrieved_at: str = ""


class ResearchReport(BaseModel):
    industry_overview: str
    market_trends: List[str] = []
    market_opportunity: str
    target_audience: str
    competitors: List[Competitor] = []
    pain_points: List[str] = []
    business_opportunities: List[str] = []
    sources: List[str] = []
    web_sources: List[WebSource] = []  # real search results retrieved by code (not LLM-generated)
    limitations: List[str] = []
    data_status: str = "No live data sources were queried."


class FundingOpportunity(BaseModel):
    name: str
    organisation: str
    category: str  # Government | Grant | Accelerator | Venture Capital | Cloud Credits
    eligibility: str
    application_process: str
    url: str = ""
    relevance: str
    # verified | url_checked | catalog_unverified | illustrative
    verification_status: str = "catalog_unverified"
    verified_on: Optional[str] = None
    source: str = ""


class FundingReport(BaseModel):
    funding_strategy: str
    opportunities: List[FundingOpportunity] = []
    notes: List[str] = []


class PitchSlide(BaseModel):
    number: int
    title: str
    key_points: List[str] = []
    speaker_notes: str = ""


class PitchDeck(BaseModel):
    version: int = 1
    value_proposition: str
    slides: List[PitchSlide] = []
    assumptions: List[str] = []
    missing_information: List[str] = []
    change_log: List[str] = []  # what the Pitch Coach changed vs the previous version


class ReviewIssue(BaseModel):
    severity: str  # high | medium | low
    criterion: str
    message: str
    slide: Optional[int] = None


class ReviewResult(BaseModel):
    criterion_scores: Dict[str, float] = {}
    criterion_max: Dict[str, float] = {}
    overall: float = 0.0
    threshold: float = 80.0
    passed: bool = False
    issues: List[ReviewIssue] = []
    unsupported_claims: List[str] = []
    missing_information: List[str] = []
    summary: str = ""


class StageRecord(BaseModel):
    stage: str
    agent: str
    status: str  # success | failed | fallback
    started_at: str
    ended_at: str
    duration_s: float
    output_summary: str = ""
    error: Optional[str] = None


class DeckVersion(BaseModel):
    attempt: int  # 0 = original draft, 1..2 = refinements
    deck: PitchDeck
    review: ReviewResult


class WorkflowResult(BaseModel):
    workflow_id: str
    startup: StartupProfile
    status: str  # completed | completed_below_threshold | failed
    llm_provider: str
    research: Optional[ResearchReport] = None
    funding: Optional[FundingReport] = None
    versions: List[DeckVersion] = []
    final_deck: Optional[PitchDeck] = None
    final_review: Optional[ReviewResult] = None
    stages: List[StageRecord] = []
    started_at: str = Field(default_factory=_utcnow)
    ended_at: Optional[str] = None
    errors: List[str] = []

    @property
    def original(self) -> Optional[DeckVersion]:
        return self.versions[0] if self.versions else None

    @property
    def refinement_count(self) -> int:
        return max(len(self.versions) - 1, 0)


REQUIRED_SLIDE_TITLES = [
    "Cover",
    "Problem Statement",
    "Proposed Solution",
    "Product Overview",
    "Market Opportunity",
    "Target Customers",
    "Competitor Analysis",
    "Business Model",
    "Revenue Strategy",
    "Marketing and Growth Strategy",
    "Funding Requirements",
    "Financial Projections and Assumptions",
    "Team Overview",
    "Roadmap",
    "Investment Proposal",
]
