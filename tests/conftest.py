import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from models.schemas import StartupProfile  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Every test gets its own data dir (chroma, logs, workflows) and the offline LLM."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LLM_PROVIDER", "offline")
    monkeypatch.setenv("QUALITY_THRESHOLD", "80")
    monkeypatch.setenv("MAX_REFINEMENTS", "2")
    # app logger handlers are process-wide; point them at the tmp dir by clearing
    import logging
    lg = logging.getLogger("startup_accelerator")
    for h in list(lg.handlers):
        lg.removeHandler(h)
        h.close()
    yield


@pytest.fixture
def sample_profile() -> StartupProfile:
    data = json.loads((ROOT / "data" / "samples" / "sample_startup.json").read_text(encoding="utf-8"))
    return StartupProfile(**data)


@pytest.fixture
def other_profile() -> StartupProfile:
    return StartupProfile(
        name="PayNest", industry="Fintech",
        description="PayNest offers instant micro-loans to street vendors through a mobile wallet in Brazil.",
        problem="Street vendors cannot access affordable short-term credit from banks.",
        solution="A wallet that scores vendors on sales history and offers instant small loans.",
        target_audience="Street vendors and market traders", location="Sao Paulo, Brazil",
        business_model="Interest and a small origination fee", stage="Prototype", funding_requirement_usd=400000)
