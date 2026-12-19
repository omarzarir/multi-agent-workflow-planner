"""Command-line demo: run the whole multi-agent workflow without the UI.

Usage:
    python run_demo.py                      # runs the bundled sample startup (KrishiLink)
    python run_demo.py --industry fintech   # quick start from just a domain/industry
    python run_demo.py --profile my.json    # your own profile JSON
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from memory.vector_store import VectorMemory
from models.schemas import StartupProfile
from monitoring.logger import load_events
from orchestration.workflow import WorkflowOrchestrator
from utils.config import get_settings

ROOT = Path(__file__).parent


def profile_from_industry(industry: str) -> StartupProfile:
    """Spec requirement: 'Takes a startup domain or industry as input'."""
    return StartupProfile(
        name=f"{industry.title()} Startup", industry=industry,
        description=f"An early-stage {industry} startup looking to build a product for underserved customers.",
        problem=f"Customers in the {industry} space face costly, fragmented and hard-to-use solutions.",
        solution=f"A simple digital product that makes {industry} services easier and more affordable.",
        target_audience=f"Early adopters in the {industry} market", location="India",
        business_model="Subscription plus transaction fees", stage="Idea", funding_requirement_usd=100000)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", help="path to a startup profile JSON file")
    ap.add_argument("--industry", help="start from only an industry/domain, e.g. fintech")
    a = ap.parse_args()
    if a.industry:
        profile = profile_from_industry(a.industry)
    else:
        path = Path(a.profile) if a.profile else ROOT / "data" / "samples" / "sample_startup.json"
        profile = StartupProfile(**json.loads(path.read_text(encoding="utf-8")))
    s = get_settings()
    print(f"LLM provider: {s.llm_provider} | threshold {s.quality_threshold} | max refinements {s.max_refinements}")
    res = WorkflowOrchestrator(memory=VectorMemory()).run(profile, on_progress=lambda m: print(f"  >> {m}"))
    print("\n=== RESULT ===")
    print(f"Workflow : {res.workflow_id}\nStatus   : {res.status}")
    for v in res.versions:
        label = "original draft" if v.attempt == 0 else f"refinement {v.attempt}"
        print(f"  {label:<16} deck v{v.deck.version}  score {v.review.overall:>5}  passed={v.review.passed}")
    if res.final_deck:
        print(f"\nFinal pitch deck outline ({len(res.final_deck.slides)} slides):")
        for sl in res.final_deck.slides:
            print(f"  {sl.number:>2}. {sl.title}")
    print("\nHandoffs:")
    for e in load_events(res.workflow_id, logs_dir=s.logs_dir):
        if e["event_type"] == "handoff":
            print(f"  {e['from_agent']} -> {e['to_agent']}: {e['artifact']}")
    print(f"\nLog file : {s.logs_dir / 'events.jsonl'}")
    return 0 if res.status != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
