"""Deterministic content generators used by the OFFLINE demo LLM.

IMPORTANT HONESTY NOTE
----------------------
These generators contain NO live market data. They turn the founder's own profile plus a
small *qualitative* domain template into structured output so the whole multi-agent
pipeline (handoffs, memory, scoring, feedback loop, reports, UI) can be run, tested and
demonstrated without an API key. The first pitch draft is intentionally a quick
"template-first" pass (like a typical first LLM draft); the refinement step then applies
the reviewer's concrete feedback. For real research quality, set LLM_PROVIDER to a real
provider in .env.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List

from models.schemas import (REQUIRED_SLIDE_TITLES, Competitor, FundingOpportunity, FundingReport,
                            PitchDeck, PitchSlide, ResearchReport, ReviewResult, StartupProfile)
from orchestration.feedback import RISKY_PATTERNS, TAG_RE
from utils.helpers import format_usd

DOMAINS: Dict[str, Dict[str, Any]] = {
    "agritech": {
        "keys": ["agri", "farm", "crop", "agriculture"],
        "overview": "Agriculture technology applies software, data and logistics to farming and agri-supply chains.",
        "trends": ["Growing use of smartphones among farmers enables digital advisory and marketplace services",
                   "Interest in traceability and direct farm-to-buyer supply chains",
                   "Climate variability is increasing demand for data-driven crop planning",
                   "Public and private programmes are encouraging agri-digitisation"],
        "pains": ["Farmers often depend on intermediaries and lack transparent price information",
                  "Limited access to timely, localised agronomy advice",
                  "Post-harvest losses caused by weak storage and transport links",
                  "Difficulty accessing formal credit and inputs"],
        "competitors": [("Large agri-input and marketplace platforms", "Established platform", "Scale, brand and capital", "Often generic; limited hyper-local support"),
                        ("Other agritech startups in the region", "Direct competitor", "Domain focus and agility", "Limited reach and funding"),
                        ("Traditional mandi / middleman networks", "Incumbent channel", "Trust, relationships and cash liquidity", "Opaque pricing; low transparency"),
                        ("Government advisory and e-marketplace portals", "Public alternative", "Credibility and free access", "Slow updates; poor UX")],
        "opps": ["Hyper-local advisory in regional languages", "Fair-price discovery connecting farmers to buyers",
                 "Bundled input financing with partners", "Aggregation to reduce logistics cost"],
    },
    "healthtech": {
        "keys": ["health", "medical", "clinic", "patient", "hospital"],
        "overview": "Healthtech covers digital tools that improve care delivery, access and health-system efficiency.",
        "trends": ["Telemedicine and remote monitoring are becoming normal parts of care",
                   "Digitisation of health records and interoperability standards",
                   "Growing attention to preventive care and chronic-disease management",
                   "Regulatory scrutiny on data privacy and clinical claims"],
        "pains": ["Patients struggle to access timely specialist care", "Clinicians lose time to administrative work",
                  "Fragmented records make continuity of care difficult", "Affordability of care and diagnostics"],
        "competitors": [("Established telehealth and hospital platforms", "Established platform", "Brand, clinical networks", "Slower to adapt; high cost"),
                        ("Other digital-health startups", "Direct competitor", "Focused product", "Unproven clinical outcomes"),
                        ("Traditional clinics and nursing homes", "Incumbent channel", "Trust and physical presence", "Capacity and access limits")],
        "opps": ["Workflow tools that reduce clinician admin burden", "Remote follow-up for chronic conditions",
                 "Partnerships with clinics for pilots", "Patient-education and adherence tools"],
    },
    "fintech": {
        "keys": ["fintech", "finance", "payment", "lending", "bank", "insurance"],
        "overview": "Fintech uses software to deliver payments, lending, savings, insurance and financial infrastructure.",
        "trends": ["Real-time digital payments are mainstream in many markets", "Embedded finance inside non-financial apps",
                   "Regulators emphasise KYC, data protection and consumer protection",
                   "Alternative data is used for credit assessment"],
        "pains": ["Small businesses and individuals are underserved by traditional credit", "High friction in onboarding and KYC",
                  "Opaque fees and poor financial literacy", "Fraud and trust concerns"],
        "competitors": [("Incumbent banks and NBFCs", "Incumbent", "Licences, balance sheets and trust", "Legacy processes; slow product cycles"),
                        ("Established fintech apps", "Established platform", "Scale and user base", "Generic offerings"),
                        ("Informal lenders and cash networks", "Informal alternative", "Proximity and speed", "High cost; no consumer protection")],
        "opps": ["Serving niches that incumbents under-serve", "Embedded finance via partnerships",
                 "Transparent pricing as a differentiator", "Compliance-as-a-feature"],
    },
    "edtech": {
        "keys": ["edtech", "education", "learning", "school", "student"],
        "overview": "Education technology applies digital tools to teaching, learning and skills development.",
        "trends": ["Blended and self-paced learning are common", "Demand for job-oriented skills and micro-credentials",
                   "Adoption of AI-assisted tutoring and feedback", "Concern about learner outcomes and engagement"],
        "pains": ["Low engagement and completion in online courses", "Uneven quality of teaching content",
                  "Limited personalised feedback", "Affordability and device/connectivity gaps"],
        "competitors": [("Large online learning marketplaces", "Established platform", "Content breadth and brand", "Low personalisation"),
                        ("Other edtech startups", "Direct competitor", "Niche focus", "Limited funding"),
                        ("Schools, tutors and coaching centres", "Incumbent channel", "Trust and local presence", "Capacity and cost")],
        "opps": ["Outcome-focused programmes with measurable results", "B2B2C partnerships with institutions",
                 "Regional-language content", "Teacher-assist tooling"],
    },
}
GENERIC = {
    "overview": "This sector is analysed here from the founder's own description because no sector template matched.",
    "trends": ["Digital adoption among the target customers is increasing",
               "Customers expect simple, mobile-first experiences",
               "Funding and support programmes increasingly target technology startups",
               "Data privacy and regulatory expectations are rising"],
    "pains": ["Existing solutions are costly, fragmented or hard to use", "Customers lack clear, trustworthy information",
              "Manual processes cause delay and error", "Limited local-context solutions"],
    "competitors": [("Established incumbents", "Incumbent", "Brand, distribution and capital", "Slow to innovate"),
                    ("Other startups in the same space", "Direct competitor", "Agility and focus", "Limited resources"),
                    ("Manual / do-nothing alternatives", "Status quo", "Zero switching cost", "Inefficient and error-prone")],
    "opps": ["Serve a focused niche first", "Partner with incumbents for distribution",
             "Use data from early users to improve the product", "Differentiate on trust and simplicity"],
}


def _domain(profile: StartupProfile) -> Dict[str, Any]:
    text = f"{profile.industry} {profile.description}".lower()
    for d in DOMAINS.values():
        if any(k in text for k in d["keys"]):
            return d
    return GENERIC


# ------------------------------------------------------------------ research -----
def make_research(profile: StartupProfile, memory_note: str = "") -> ResearchReport:
    d = _domain(profile)
    comps = [Competitor(name=f"[To be named by founder] {n}", category=c, strengths=s, weaknesses=w, verified=False)
             for n, c, s, w in d["competitors"]]
    limitations = [
        "No live web, database or market-size source was queried; there are no market statistics in this report",
        "Competitor entries are CATEGORIES, not verified companies; the founder must name and verify real competitors",
        "Trends are qualitative and drawn from a generic sector template; confirm each with a cited source",
        "Findings reflect the founder's own description of the problem and audience",
    ]
    if memory_note:
        limitations.append("Prior-session memory for this startup was retrieved and considered as context")
    return ResearchReport(
        industry_overview=(f"{profile.name} operates in {profile.industry} in {profile.location}. {d['overview']} "
                           f"The startup focuses on: {profile.description}"),
        market_trends=d["trends"],
        market_opportunity=(f"The opportunity is to address this problem: {profile.problem} "
                            f"Serving {profile.target_audience} in {profile.location} with: {profile.solution} "
                            "The size of the opportunity is not quantified here and must be sourced."),
        target_audience=(f"Primary audience: {profile.target_audience}. Location focus: {profile.location}. "
                         f"Business model context: {profile.business_model}."),
        competitors=comps,
        pain_points=[profile.problem] + d["pains"],
        business_opportunities=d["opps"],
        sources=["Founder-provided startup profile (primary input)",
                 "Built-in qualitative sector template (agents/offline_content.py) - not an external source"],
        limitations=limitations,
        data_status="OFFLINE DEMO MODE - no live data sources were queried.",
    )


# ------------------------------------------------------------------- funding -----
def make_funding(profile: StartupProfile, candidates: List[Dict[str, Any]]) -> FundingReport:
    opps = []
    for c in candidates:
        illustrative = not c.get("url")
        opps.append(FundingOpportunity(
            name=c["name"], organisation=c["organisation"], category=c["category"],
            eligibility=("ILLUSTRATIVE category: eligibility depends on the specific fund; research required."
                         if illustrative else
                         "Not verified in this catalog. Check the official programme page for current eligibility rules."),
            application_process=("Identify specific funds, then follow each fund's own process."
                                 if illustrative else "Apply through the official programme page; confirm the current call/cycle there."),
            url=c.get("url", ""),
            relevance=(f"Fit signals from the founder profile: stage '{profile.stage.value}', location "
                       f"'{profile.location}', industry '{profile.industry}'. Programme type: {c.get('programme_type', 'n/a')}. "
                       f"Catalog match score {c.get('match_score')}."),
            verification_status="illustrative" if illustrative else "catalog_unverified",
            verified_on=None,
            source="data/funding_catalog.json (compiled 2026-12-19; URL not live-checked)",
        ))
    return FundingReport(
        funding_strategy=(f"{profile.name} is seeking {format_usd(profile.funding_requirement_usd)} at the "
                          f"'{profile.stage.value}' stage. Combine non-dilutive support (government/grants) and low-cost "
                          "infrastructure credits with accelerator or seed-investor outreach; check each programme's "
                          "current terms before applying."),
        opportunities=opps,
        notes=["No funding amounts are stated: none were verified.",
               "'catalog_unverified' means the URL comes from a curated list and was not live-checked.",
               "'illustrative' means a category of funder, not a specific named programme."],
    )


# --------------------------------------------------------------------- pitch -----
def make_draft_deck(p: StartupProfile, r: ResearchReport, f: FundingReport) -> PitchDeck:
    """Fast first-pass deck. Deliberately generic: this is what the reviewer then critiques."""
    ask = format_usd(p.funding_requirement_usd)
    top = [o.name for o in f.opportunities[:3]]
    pts = {
        "Cover": [f"{p.name} - {p.industry} startup in {p.location}", "Investor pitch deck"],
        "Problem Statement": [p.problem, r.pain_points[1] if len(r.pain_points) > 1 else p.problem],
        "Proposed Solution": [p.solution, f"Built for {p.target_audience}"],
        "Product Overview": [p.description, "Simple, mobile-first experience"],
        "Market Opportunity": [f"{p.industry} is a fast-growing market", "Significant unmet demand in " + p.location],
        "Target Customers": [p.target_audience, r.target_audience[:140]],
        "Competitor Analysis": [f"Competitive landscape: {r.competitors[0].category}, {r.competitors[1].category}" if len(r.competitors) > 1 else "Competitive landscape reviewed",
                                "We are better than every alternative"],
        "Business Model": [p.business_model, "Scalable and capital-efficient"],
        "Revenue Strategy": [p.business_model, "Multiple revenue streams"],
        "Marketing and Growth Strategy": ["Partnerships and community-led growth", "Digital channels"],
        "Funding Requirements": [f"Seeking {ask}", "Funds will be used for product, team and go-to-market"],
        "Financial Projections and Assumptions": ["Rapidly growing revenue", "Healthy margins at scale"],
        "Team Overview": ["Strong team with relevant experience", "Advisors and partners"],
        "Roadmap": [f"Current stage: {p.stage.value}", "Launch, scale, expand"],
        "Investment Proposal": [f"Raising {ask}", f"Funding paths considered: {', '.join(top)}"],
    }
    slides = [PitchSlide(number=i + 1, title=t, key_points=pts[t],
                         speaker_notes=f"Draft speaker notes for {t}.")
              for i, t in enumerate(REQUIRED_SLIDE_TITLES)]
    return PitchDeck(version=1,
                     value_proposition=f"{p.name}: {p.solution}",
                     slides=slides, assumptions=[], missing_information=[],
                     change_log=["Initial draft generated by Pitch Coach from research + funding handoffs"])


SUPPLEMENT = {
    "Cover": lambda p, r, f: [f"Tagline: {p.solution[:110]}", f"Seeking {format_usd(p.funding_requirement_usd)} | Stage: {p.stage.value}"],
    "Problem Statement": lambda p, r, f: [f"Who is affected: {p.target_audience}"] + r.pain_points[2:4],
    "Proposed Solution": lambda p, r, f: [f"How it addresses the problem: {p.problem[:120]}", "Differentiation to be evidenced with customer interviews [PLACEHOLDER: evidence]"],
    "Product Overview": lambda p, r, f: [f"Current stage: {p.stage.value}", "Core features and screenshots [PLACEHOLDER: product demo link]", "Technology and data approach to be detailed by founder"],
    "Market Opportunity": lambda p, r, f: [r.market_trends[0], r.market_trends[1] if len(r.market_trends) > 1 else r.market_trends[0],
                                           "Market size (TAM/SAM/SOM): [PLACEHOLDER: cite a sourced figure]"],
    "Target Customers": lambda p, r, f: [f"Geography: {p.location}", "Customer segments and personas [PLACEHOLDER: interview findings]"],
    "Competitor Analysis": lambda p, r, f: [f"{c.category}: strengths - {c.strengths}; gaps - {c.weaknesses}" for c in r.competitors[:3]] + ["Differentiation to be validated [ASSUMPTION: positioning vs named competitors]"],
    "Business Model": lambda p, r, f: [f"Who pays: {p.target_audience}", "Unit economics [PLACEHOLDER: price, cost to serve, margin]"],
    "Revenue Strategy": lambda p, r, f: ["Pricing approach to be tested with pilot customers [ASSUMPTION: pricing]", "Revenue streams: " + p.business_model[:110], "Sales motion and conversion [ASSUMPTION: conversion path]"],
    "Marketing and Growth Strategy": lambda p, r, f: ["Channels: partnerships, community and local-language digital outreach [ASSUMPTION: channel mix]", f"Beachhead: {p.location}", "Acquisition cost and retention targets [PLACEHOLDER: CAC/LTV]"],
    "Funding Requirements": lambda p, r, f: [f"Total ask: {format_usd(p.funding_requirement_usd)}", "Use-of-funds split [PLACEHOLDER: allocation across product, team, go-to-market]",
                                             "Non-dilutive and accelerator options under review: " + "; ".join(o.name for o in f.opportunities[:3]) + " (funding catalog - unverified)"],
    "Financial Projections and Assumptions": lambda p, r, f: ["Revenue forecast [PLACEHOLDER: 3-year revenue model]", "Key assumptions listed in the Assumptions section [ASSUMPTION: pricing, conversion, retention]", "Runway and burn [PLACEHOLDER: monthly burn and runway]"],
    "Team Overview": lambda p, r, f: ["Founders and roles [PLACEHOLDER: names, roles, credentials]", "Key hires planned [PLACEHOLDER: roles]", "Advisors [PLACEHOLDER: names and relevance]"],
    "Roadmap": lambda p, r, f: ["Next 6 months: validate with pilot users [ASSUMPTION: timeline]", "Next 12-18 months: expand to adjacent segments [ASSUMPTION: timeline]", "Milestones tied to funding tranches [PLACEHOLDER: dates]"],
    "Investment Proposal": lambda p, r, f: ["Instrument and terms [PLACEHOLDER: equity/convertible/grant]", "Milestones the round will unlock [PLACEHOLDER: milestones]", "Contact: founder details [PLACEHOLDER]"],
}

REPLACEMENTS = [
    (re.compile(r"is a fast[- ]growing market", re.I), "is a sector with positive adoption signals [ASSUMPTION: growth to be evidenced with a cited source]"),
    (re.compile(r"Significant unmet demand in (.+)", re.I), r"Unmet demand in \1 to be validated [ASSUMPTION: demand evidence from customer interviews]"),
    (re.compile(r"We are better than every alternative", re.I), "Positioning versus alternatives [ASSUMPTION: to be validated with customer evidence]"),
    (re.compile(r"Strong team with relevant experience", re.I), "Founding team credentials [PLACEHOLDER: names, roles and relevant experience]"),
    (re.compile(r"Rapidly growing revenue", re.I), "Revenue trajectory [PLACEHOLDER: founder's modelled revenue, with assumptions]"),
    (re.compile(r"Healthy margins at scale", re.I), "Margin profile [ASSUMPTION: depends on pricing and cost-to-serve, not yet modelled]"),
    (re.compile(r"Scalable and capital-efficient", re.I), "Scalability and capital efficiency [ASSUMPTION: to be supported by unit economics]"),
]


def refine_deck(deck: PitchDeck, review: ReviewResult, p: StartupProfile, r: ResearchReport,
                f: FundingReport, attempt: int) -> PitchDeck:
    """Apply reviewer feedback to produce the next deck version (deterministic)."""
    log: List[str] = [f"Refinement {attempt}: responding to {len(review.issues)} reviewer issue(s) "
                      f"(score {review.overall} < {review.threshold})"]
    new_slides = []
    for s in deck.slides:
        kps = list(s.key_points)
        before = list(kps)
        # 1. neutralise unsupported claims
        fixed = []
        for kp in kps:
            if not TAG_RE.search(kp):
                for pat, rep in REPLACEMENTS:
                    kp = pat.sub(rep, kp)
                if any(pat.search(kp.replace(format_usd(p.funding_requirement_usd), "")) for pat in RISKY_PATTERNS) and not TAG_RE.search(kp):
                    kp += " [ASSUMPTION: unverified claim - needs a cited source]"
            fixed.append(kp)
        kps = fixed
        # 2. thin slides -> add evidence-based / placeholder points
        sup = SUPPLEMENT[s.title](p, r, f)
        for extra in sup:
            if len(kps) >= 4:
                break
            if extra not in kps and not any(extra[:40] == k[:40] for k in kps):
                kps.append(extra)
        # 3. mandatory placeholders on team/financial slides
        if s.title in ("Team Overview", "Financial Projections and Assumptions") and not any(TAG_RE.search(k) for k in kps):
            kps.append(sup[0])
        if kps != before:
            log.append(f"Slide {s.number} '{s.title}': rewrote/expanded key points ({len(before)} -> {len(kps)})")
        new_slides.append(PitchSlide(number=s.number, title=s.title, key_points=kps,
                                     speaker_notes=s.speaker_notes if "Draft speaker" not in s.speaker_notes else
                                     f"Explain '{s.title}' in about 60 seconds. Replace every bracketed tag with real founder data before presenting."))
    assumptions = deck.assumptions or [
        "[ASSUMPTION] Pricing is validated through pilot customers before it is published to investors",
        "[ASSUMPTION] The target audience can be reached through the stated channels at an acceptable acquisition cost",
        "[ASSUMPTION] Customers will keep using the product after onboarding (retention not yet measured)",
        "[ASSUMPTION] Funding programmes listed are still open; each must be verified on its official page",
    ]
    missing = deck.missing_information or [
        "Team credentials: founder names, roles, prior experience and advisors",
        "Financial model: revenue forecast, burn rate, runway and unit economics",
        "Traction evidence: pilot users, letters of intent, customer interviews",
        "Market size: a sourced TAM/SAM/SOM figure",
        "Named, verified competitors with sources",
        "Legal and IP status (incorporation, licences, IP ownership)",
    ]
    if assumptions != deck.assumptions:
        log.append(f"Added {len(assumptions)} explicit assumptions")
    if missing != deck.missing_information:
        log.append(f"Added {len(missing)} missing-information items for the founder to supply")
    vp = deck.value_proposition
    if len(vp) < 40:
        vp = f"{p.name}: {p.solution} Built for {p.target_audience}."
    return PitchDeck(version=deck.version + 1, value_proposition=vp, slides=new_slides,
                     assumptions=assumptions, missing_information=missing, change_log=log)
