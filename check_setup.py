"""Quick connectivity check: run `python check_setup.py` before a live workflow.

Checks (never prints API keys):
  1. which provider/model is configured and whether its key variable is set
  2. one tiny LLM call (skipped for the offline provider)
  3. one web search through ddgs
"""
from __future__ import annotations

import os
import sys

from utils.config import get_settings


def main() -> int:
    s = get_settings()
    print(f"LLM_PROVIDER = {s.llm_provider}   LLM_MODEL = {s.llm_model or '(provider default)'}   WEB_SEARCH = {s.web_search}")
    ok = True
    key_env = {"openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY", "anthropic": "ANTHROPIC_API_KEY",
               "groq": "GROQ_API_KEY"}.get(s.llm_provider)
    if key_env:
        print(f"{key_env}: {'set (value hidden)' if os.getenv(key_env) else 'NOT SET'}")
        ok &= bool(os.getenv(key_env))

    if s.llm_provider == "offline":
        print("LLM call: skipped (offline demo provider)")
    elif ok:
        try:
            from agents.llm import build_llm
            reply = build_llm(s).call("Reply with exactly one word: pong")
            print(f"LLM call: OK -> {str(reply).strip()[:60]!r}")
        except Exception as exc:  # noqa: BLE001
            ok = False
            print(f"LLM call: FAILED -> {type(exc).__name__}: {str(exc)[:300]}")

    try:
        from utils.web_search import search_one
        rows, backend, err = search_one("startup accelerator India grants", 3)
        if rows:
            print(f"Web search: OK -> {len(rows)} usable result(s) via '{backend}'; first: {rows[0].get('href') or rows[0].get('url')}")
        else:
            print(f"Web search: FAILED -> no usable http(s) results ({err})")
            print("  (the workflow still runs; the report will say that no live sources were obtained)")
    except Exception as exc:  # noqa: BLE001
        print(f"Web search: FAILED -> {type(exc).__name__}: {str(exc)[:200]}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())