"""Live web search for the Research Agent.

Design rules (anti-fabrication):
* Search is done by CODE before the LLM runs. The LLM only sees the retrieved snippets.
* The ``web_sources`` stored in the report are the retrieved results themselves - the LLM cannot add,
  edit or invent URLs. Anything it lists in ``sources`` that is not a retrieved URL is dropped.
* Any failure (no network, rate limit, library missing) returns an empty list plus a human-readable
  note. The workflow then continues and states honestly that no live sources were obtained.
Backend: the keyless `ddgs` metasearch library (no API key). Results depend on the user's network.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Tuple
from urllib.parse import urlparse

from models.schemas import StartupProfile, WebSource
from utils.config import get_settings


def web_search_enabled() -> bool:
    s = get_settings()
    if s.web_search == "on":
        return True
    if s.web_search == "off":
        return False
    return s.llm_provider != "offline"  # auto: only with a real LLM


def build_queries(profile: StartupProfile) -> List[str]:
    loc = profile.location.split(",")[-1].strip() or profile.location
    return [
        f"{profile.industry} market size trends {loc}",
        f"{profile.industry} startups competitors {profile.location}",
        f"{profile.industry} {profile.target_audience} problems solutions",
    ]


# Backends are tried in this order until one returns real http(s) links. Some backends return relative
# tracking redirects (e.g. "/go/v1/...") which are not usable URLs, so those rows are discarded.
BACKENDS = ("duckduckgo", "brave", "startpage", "yahoo", "mojeek")


def _ddgs_text(query: str, max_results: int, backend: str = "auto") -> list:
    from ddgs import DDGS  # imported lazily: optional dependency
    return list(DDGS(timeout=15).text(query, max_results=max_results, backend=backend))


def _row_url(r: dict) -> str:
    return (r.get("href") or r.get("url") or "").strip()


def search_one(query: str, max_results: int) -> Tuple[list, str, str]:
    """Return (valid_rows, backend_used, error). Valid rows have an absolute http(s) URL."""
    last_err = ""
    for backend in BACKENDS:
        try:
            rows = _ddgs_text(query, max_results, backend)
        except Exception as exc:  # noqa: BLE001 - network/library errors must never crash the workflow
            last_err = f"{backend}: {type(exc).__name__}: {str(exc)[:100]}"
            continue
        valid = [r for r in rows if urlparse(_row_url(r)).scheme in ("http", "https")
                 and urlparse(_row_url(r)).netloc]
        if valid:
            return valid, backend, ""
        last_err = f"{backend}: no absolute http(s) links in {len(rows)} row(s)"
    return [], "", last_err


def search_sources(profile: StartupProfile, per_query: int = 4, max_total: int = 10) -> Tuple[List[WebSource], str]:
    """Return (sources, note). ``note`` is empty on full success, otherwise explains what went wrong."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out: List[WebSource] = []
    seen = set()
    errors: List[str] = []
    for q in build_queries(profile):
        rows, _backend, err = search_one(q, per_query)
        if err:
            errors.append(err)
        for r in rows:
            url = _row_url(r)
            if url in seen:
                continue
            seen.add(url)
            out.append(WebSource(title=(r.get("title") or url)[:200], url=url,
                                 snippet=(r.get("body") or r.get("snippet") or "")[:500],
                                 query=q, retrieved_at=now))
            if len(out) >= max_total:
                return out, ""
    note = ""
    if not out:
        note = "Web search returned no usable results" + (f" ({errors[0]})" if errors else "")
    elif errors:
        note = f"{len(errors)} of 3 search queries failed ({errors[0]})"
    return out, note


def format_for_prompt(sources: List[WebSource]) -> str:
    if not sources:
        return ""
    lines = ["WEB SEARCH RESULTS (retrieved by code just now; the ONLY external sources you may rely on):"]
    for i, w in enumerate(sources, 1):
        lines.append(f"[{i}] {w.title}\n    URL: {w.url}\n    Snippet: {w.snippet}")
    return "\n".join(lines)