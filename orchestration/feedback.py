"""Quality scoring (deterministic rubric) and the refinement-loop decision logic.

Scoring methodology (100 points total, weights below). The LLM reviewer contributes
qualitative comments, but the NUMBER is computed here so it is auditable and reproducible.

  research_completeness       20  required sections present and non-trivial
  market_relevance            15  research vocabulary overlaps the startup's own problem/audience
  funding_suitability         15  >=3 options, URL or 'illustrative' flag, eligibility+process, category diversity
  pitch_structure             20  all 15 required slides in order, >=3 key points each, value proposition
  information_consistency     10  ask amount, startup name, industry consistent across the deck
  missing_information         10  unknowns listed, assumptions stated, placeholders on team/financial slides
  unsupported_claims          10  -2.5 per unsourced superlative / statistic / money figure (min 0)
"""
from __future__ import annotations

import re
from typing import Dict, List, Tuple

from models.schemas import (REQUIRED_SLIDE_TITLES, FundingReport, PitchDeck, ResearchReport,
                            ReviewIssue, ReviewResult, StartupProfile)
from utils.helpers import format_usd, tokenize

WEIGHTS: Dict[str, float] = {
    "research_completeness": 20,
    "market_relevance": 15,
    "funding_suitability": 15,
    "pitch_structure": 20,
    "information_consistency": 10,
    "missing_information": 10,
    "unsupported_claims": 10,
}

TAG_RE = re.compile(r"\[(ASSUMPTION|PLACEHOLDER|ILLUSTRATIVE|UNVERIFIED)", re.I)
RISKY_PATTERNS = [
    re.compile(r"\d+(\.\d+)?\s?%"),
    re.compile(r"\$\s?\d"),
    re.compile(r"\b\d+(\.\d+)?\s?(billion|million|bn|crore|lakh)\b", re.I),
    re.compile(r"\b(fast[- ]growing|rapidly growing|market leader|leading provider|best[- ]in[- ]class|"
               r"world[- ]class|proven|guaranteed|first[- ]mover|strong team|experienced team|"
               r"explosive growth|unmatched|#1|number one)\b", re.I),
]
STOP = set("a an the of and or to in for on with by from is are be as at it its this that their our "
           "we you they into more than can will not no use using who which how what".split())


def _stem(w: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _keywords(text: str) -> set:
    return {_stem(t) for t in tokenize(text) if t not in STOP and len(t) > 3}


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z ]", "", t.lower()).strip()


def research_text(r: ResearchReport) -> str:
    parts = [r.industry_overview, r.market_opportunity, r.target_audience, *r.market_trends,
             *r.pain_points, *r.business_opportunities,
             *[f"{c.name} {c.category} {c.strengths} {c.weaknesses}" for c in r.competitors]]
    return "\n".join(parts)


def deck_segments(d: PitchDeck) -> List[Tuple[str, int]]:
    segs: List[Tuple[str, int]] = [(d.value_proposition, 0)]
    for s in d.slides:
        segs.append((s.title, s.number))
        segs += [(kp, s.number) for kp in s.key_points]
    return segs


def find_unsupported_claims(deck: PitchDeck, research: ResearchReport, profile: StartupProfile) -> List[Tuple[str, int]]:
    ask = format_usd(profile.funding_requirement_usd)
    found: List[Tuple[str, int]] = []
    segs = deck_segments(deck) + [(t, 0) for t in
                                  [research.industry_overview, research.market_opportunity, *research.market_trends,
                                   *research.business_opportunities]]
    for text, slide in segs:
        if TAG_RE.search(text):
            continue
        scan = text.replace(ask, "")  # the founder's own ask is allowed
        if any(p.search(scan) for p in RISKY_PATTERNS):
            found.append((text, slide))
    return found


def score_workflow(profile: StartupProfile, research: ResearchReport, funding: FundingReport,
                   deck: PitchDeck, threshold: float = 80.0) -> ReviewResult:
    issues: List[ReviewIssue] = []
    scores: Dict[str, float] = {}

    def add(sev, crit, msg, slide=None):
        issues.append(ReviewIssue(severity=sev, criterion=crit, message=msg, slide=slide))

    # 1. research completeness -------------------------------------------------
    checks = [
        (len(research.industry_overview) >= 80, "Industry overview is missing or too short"),
        (len(research.market_opportunity) >= 60, "Market opportunity section is missing or too short"),
        (len(research.target_audience) >= 20, "Target audience section is missing"),
        (len(research.market_trends) >= 3, "Fewer than 3 market trends"),
        (len(research.competitors) >= 3, "Fewer than 3 competitors / competitor categories"),
        (len(research.pain_points) >= 3, "Fewer than 3 customer pain points"),
        (len(research.business_opportunities) >= 3, "Fewer than 3 business opportunities"),
        (len(research.sources) >= 1, "No research sources listed"),
        (len(research.limitations) >= 1, "Research limitations not stated"),
    ]
    for ok, msg in checks:
        if not ok:
            add("high", "research_completeness", msg)
    scores["research_completeness"] = WEIGHTS["research_completeness"] * sum(ok for ok, _ in checks) / len(checks)

    # 2. market relevance -------------------------------------------------------
    prof_kw = _keywords(" ".join([profile.industry, profile.problem, profile.target_audience, profile.solution]))
    res_kw = _keywords(research_text(research))
    ratio = len(prof_kw & res_kw) / max(len(prof_kw), 1)
    scores["market_relevance"] = WEIGHTS["market_relevance"] * min(1.0, ratio / 0.5)
    if ratio < 0.5:
        add("medium", "market_relevance",
            f"Research covers only {ratio:.0%} of the startup's own problem/audience vocabulary")

    # 3. funding suitability ----------------------------------------------------
    f = funding.opportunities
    pts = 0.0
    if len(f) >= 3:
        pts += 6
    else:
        add("high", "funding_suitability", "Fewer than 3 funding opportunities identified")
    if f and all(o.url or o.verification_status == "illustrative" or o.source for o in f):
        pts += 3
    else:
        add("medium", "funding_suitability", "Some opportunities have neither an official URL nor an 'illustrative' flag")
    if f and all(o.eligibility.strip() and o.application_process.strip() for o in f):
        pts += 3
    else:
        add("medium", "funding_suitability", "Some opportunities lack eligibility or application-process text")
    if len({o.category for o in f}) >= 3:
        pts += 3
    else:
        add("low", "funding_suitability", "Funding categories are not diverse (<3 categories)")
    for o in f:
        if o.verification_status == "verified" and not o.verified_on:
            pts = max(0, pts - 1)
            add("medium", "funding_suitability", f"'{o.name}' is marked verified without a verification date")
    scores["funding_suitability"] = min(WEIGHTS["funding_suitability"], pts)

    # 4. pitch structure --------------------------------------------------------
    pts = 0.0
    got = [_norm_title(s.title) for s in deck.slides]
    want = [_norm_title(t) for t in REQUIRED_SLIDE_TITLES]
    if got == want:
        pts += 10
    else:
        missing = [t for t in REQUIRED_SLIDE_TITLES if _norm_title(t) not in got]
        add("high", "pitch_structure",
            f"Slide sequence differs from the required 15-slide structure; missing: {', '.join(missing) or 'order only'}")
        pts += 10 * len([w for w in want if w in got]) / len(want) * 0.5
    thin = [s for s in deck.slides if len(s.key_points) < 3]
    if deck.slides:
        pts += 8 * (1 - len(thin) / len(deck.slides))
    for s in thin:
        add("medium", "pitch_structure", f"Slide {s.number} '{s.title}' has fewer than 3 key points", s.number)
    if len(deck.value_proposition) >= 40:
        pts += 2
    else:
        add("medium", "pitch_structure", "Value proposition is missing or too short")
    scores["pitch_structure"] = min(WEIGHTS["pitch_structure"], pts)

    # 5. consistency -------------------------------------------------------------
    pts = 0.0
    all_text = "\n".join(t for t, _ in deck_segments(deck))
    ask = format_usd(profile.funding_requirement_usd)
    fund_slides = " ".join(" ".join(s.key_points) for s in deck.slides
                           if _norm_title(s.title) in ("funding requirements", "investment proposal"))
    if ask in fund_slides:
        pts += 4
    else:
        add("high", "information_consistency", f"Funding ask {ask} does not appear on the funding/investment slides")
    cover = " ".join(" ".join([s.title, *s.key_points]) for s in deck.slides[:1])
    if profile.name.lower() in cover.lower():
        pts += 2
    else:
        add("medium", "information_consistency", "Startup name is missing from the cover slide", 1)
    if profile.industry.lower().split()[0] in all_text.lower():
        pts += 2
    else:
        add("low", "information_consistency", "Startup industry is not referenced in the deck")
    if any(o.name.lower().split()[0] in fund_slides.lower() for o in f) or "funding" in fund_slides.lower():
        pts += 2
    scores["information_consistency"] = min(WEIGHTS["information_consistency"], pts)

    # 6. missing-information handling -------------------------------------------
    pts = 0.0
    mi_text = " ".join(deck.missing_information).lower()
    if len(deck.missing_information) >= 3 and "team" in mi_text and ("financ" in mi_text or "revenue" in mi_text):
        pts += 4
    else:
        add("high", "missing_information",
            "Deck does not list missing business information (team credentials, financials, traction)")
    if len(deck.assumptions) >= 3:
        pts += 3
    else:
        add("medium", "missing_information", "Fewer than 3 explicit assumptions are stated")
    tagged = {s.number for s in deck.slides if TAG_RE.search(" ".join(s.key_points))}
    slide_by_title = {_norm_title(s.title): s.number for s in deck.slides}
    needed = {slide_by_title.get("team overview"), slide_by_title.get("financial projections and assumptions")} - {None}
    if needed and needed <= tagged:
        pts += 3
    else:
        add("medium", "missing_information",
            "Team and Financial Projections slides must carry [PLACEHOLDER]/[ASSUMPTION] tags for unknown data")
    scores["missing_information"] = min(WEIGHTS["missing_information"], pts)

    # 7. unsupported claims -------------------------------------------------------
    claims = find_unsupported_claims(deck, research, profile)
    for text, slide in claims:
        add("high", "unsupported_claims", f"Unsupported claim without source/assumption tag: '{text[:110]}'", slide or None)
    scores["unsupported_claims"] = max(0.0, WEIGHTS["unsupported_claims"] - 2.5 * len(claims))

    overall = round(sum(scores.values()), 1)
    sev_rank = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda i: sev_rank[i.severity])
    return ReviewResult(
        criterion_scores={k: round(v, 1) for k, v in scores.items()},
        criterion_max=dict(WEIGHTS),
        overall=overall, threshold=threshold, passed=overall >= threshold,
        issues=issues,
        unsupported_claims=[t for t, _ in claims],
        missing_information=list(deck.missing_information),
        summary=(f"Overall quality score {overall}/100 against a threshold of {threshold}. "
                 f"{len(issues)} issue(s) found ({sum(i.severity == 'high' for i in issues)} high)."),
    )


def needs_refinement(review: ReviewResult, attempt_number: int, max_refinements: int) -> Tuple[bool, str]:
    """Decision rule for the feedback loop. attempt_number = refinements already done."""
    if review.passed:
        return False, "accepted: score meets threshold"
    if attempt_number >= max_refinements:
        return False, f"stopped: maximum of {max_refinements} refinements reached"
    return True, f"refine: score {review.overall} < threshold {review.threshold}"
