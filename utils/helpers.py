"""Small shared helpers."""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, List, Type, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def new_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def truncate(text: Any, limit: int = 240) -> str:
    s = " ".join(str(text).split())
    return s if len(s) <= limit else s[: limit - 1] + "…"


def extract_json_objects(text: str) -> List[dict]:
    """Return every top-level JSON object embedded in free text (handles ``` fences)."""
    dec = json.JSONDecoder()
    out: List[dict] = []
    i = 0
    while True:
        i = text.find("{", i)
        if i < 0:
            break
        try:
            obj, end = dec.raw_decode(text[i:])
        except ValueError:
            i += 1
            continue
        if isinstance(obj, dict):
            out.append(obj)
        i += end
    return out


def parse_model(raw: str, model: Type[T]) -> T:
    """Parse an agent's raw text output into a Pydantic model.

    Picks the JSON object that validates against `model` (largest first).
    Raises ValueError when nothing validates, so the caller can retry/fallback.
    """
    candidates = sorted(extract_json_objects(raw or ""), key=lambda d: -len(json.dumps(d)))
    last_err: Exception | None = None
    for obj in candidates:
        try:
            return model.model_validate(obj)
        except Exception as exc:  # noqa: BLE001
            last_err = exc
    raise ValueError(f"Agent output did not match {model.__name__}: {last_err or 'no JSON found'}")


def tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def format_usd(amount: float) -> str:
    return f"${amount:,.0f}"


def schema_json(model: Type[BaseModel]) -> str:
    """Compact JSON-schema text to embed in prompts."""
    return json.dumps(model.model_json_schema(), separators=(",", ":"))
