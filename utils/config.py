"""Central configuration. All settings come from environment variables / .env."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]

# CrewAI telemetry is disabled: the project must run privately and offline-capable.
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")  # ChromaDB telemetry off

SUPPORTED_PROVIDERS = ("offline", "openai", "gemini", "anthropic", "groq", "ollama")


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    llm_model: str
    llm_temperature: float
    quality_threshold: int
    max_refinements: int
    embedding_backend: str
    web_search: str
    data_dir: Path
    chroma_dir: Path
    logs_dir: Path
    reports_dir: Path
    funding_catalog_path: Path
    app_name: str = "Startup Accelerator AI - Multi-Agent Workflow Planner"


def get_settings() -> Settings:
    """Read settings fresh on every call so tests can override env vars."""
    load_dotenv(ROOT_DIR / ".env", override=False)
    provider = os.getenv("LLM_PROVIDER", "offline").strip().lower()
    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(
            f"LLM_PROVIDER='{provider}' is not supported. Choose one of {SUPPORTED_PROVIDERS}."
        )
    data_dir = Path(os.getenv("DATA_DIR", str(ROOT_DIR / "data"))).resolve()
    s = Settings(
        llm_provider=provider,
        llm_model=os.getenv("LLM_MODEL", "").strip(),
        llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0.2")),
        quality_threshold=int(os.getenv("QUALITY_THRESHOLD", "80")),
        max_refinements=min(int(os.getenv("MAX_REFINEMENTS", "2")), 2),  # hard cap = 2
        embedding_backend=os.getenv("EMBEDDING_BACKEND", "hash").strip().lower(),
        web_search=os.getenv("WEB_SEARCH", "auto").strip().lower(),  # auto | on | off
        data_dir=data_dir,
        chroma_dir=data_dir / "chroma",
        logs_dir=data_dir / "logs",
        reports_dir=data_dir / "reports",
        funding_catalog_path=ROOT_DIR / "data" / "funding_catalog.json",
    )
    for d in (s.data_dir, s.chroma_dir, s.logs_dir, s.reports_dir):
        d.mkdir(parents=True, exist_ok=True)
    return s
