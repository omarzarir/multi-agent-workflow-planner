"""Funding catalog loader + deterministic matching (so agents never invent programmes)."""
from __future__ import annotations

import json
from typing import Any, Dict, List

from models.schemas import StartupProfile
from utils.config import get_settings

REGION_KEYWORDS = {
    "india": ["india", "assam", "guwahati", "delhi", "mumbai", "bengal", "bangalore", "bengaluru",
              "chennai", "hyderabad", "pune", "kolkata", "north-east", "northeast"],
    "us": ["united states", "usa", "u.s.", "california", "new york", "texas"],
    "uk": ["united kingdom", "uk", "england", "london", "scotland", "wales"],
    "eu": ["germany", "france", "spain", "italy", "netherlands", "europe", "ireland", "sweden"],
}
INDUSTRY_SYNONYMS = {
    "agritech": ["agri", "farm", "crop", "agriculture"],
    "healthtech": ["health", "medical", "clinic", "hospital", "patient"],
    "fintech": ["fintech", "finance", "payment", "lending", "bank"],
    "edtech": ["edtech", "education", "learning", "school"],
}


def load_catalog() -> Dict[str, Any]:
    with get_settings().funding_catalog_path.open(encoding="utf-8") as fh:
        return json.load(fh)


def _regions_for(location: str) -> List[str]:
    loc = location.lower()
    regs = [r for r, kws in REGION_KEYWORDS.items() if any(k in loc for k in kws)]
    return regs


def _industry_tags(industry_text: str) -> List[str]:
    t = industry_text.lower()
    tags = {t}
    for tag, kws in INDUSTRY_SYNONYMS.items():
        if tag in t or any(k in t for k in kws):
            tags.add(tag)
    return list(tags)


def shortlist(profile: StartupProfile, n: int = 7) -> List[Dict[str, Any]]:
    """Score catalog entries on region / industry / stage fit and return the top n,
    keeping category diversity. Pure Python and deterministic."""
    cat = load_catalog()
    regions = _regions_for(profile.location)
    tags = _industry_tags(profile.industry + " " + profile.description)
    scored = []
    for e in cat["entries"]:
        score = 0.0
        if any(r in e["regions"] for r in regions):
            score += 3
        elif "global" in e["regions"]:
            score += 1
        else:
            continue  # region-restricted programme for a different region -> exclude
        if "any" in e["industries"]:
            score += 0.5
        elif any(t in e["industries"] or any(t in i or i in t for i in e["industries"]) for t in tags):
            score += 2
        else:
            continue  # sector-restricted and sector mismatch
        if profile.stage.value in e["stages"]:
            score += 1.5
        else:
            score -= 1
        scored.append((score, e))
    scored.sort(key=lambda x: -x[0])
    chosen, seen_cat = [], {}
    for sc, e in scored:  # first pass: diversity (max 2 per category)
        if seen_cat.get(e["category"], 0) < 2:
            chosen.append((sc, e))
            seen_cat[e["category"]] = seen_cat.get(e["category"], 0) + 1
    for sc, e in scored:  # second pass: fill remaining
        if len(chosen) >= n:
            break
        if (sc, e) not in chosen:
            chosen.append((sc, e))
    chosen = sorted(chosen, key=lambda x: -x[0])[:n]
    return [dict(e, match_score=round(sc, 2)) for sc, e in chosen]
