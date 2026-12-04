"""What the agent remembers between runs, per profile: where each source was
read up to, and which tenders it has already reported."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import demo_mode, home_dir

SCHEMA = 1


def _prefix() -> str:
    return "demo-" if demo_mode() else ""


def state_file(profile: str) -> Path:
    return home_dir() / "state" / f"{_prefix()}{profile}.json"


def load(profile: str) -> dict[str, Any]:
    path = state_file(profile)
    if not path.exists():
        return {"schema": SCHEMA, "cursors": {"placsp": None, "ted": None}, "seen": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != SCHEMA:
        raise ValueError(f"{path} has schema {data.get('schema')!r}; expected {SCHEMA}")
    return data


def save(profile: str, data: dict[str, Any]) -> None:
    path = state_file(profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
