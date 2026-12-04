"""Tenders Electronic Daily (TED), the EU's procurement journal: Search API v3.

Anonymous, no key. Only tenders above the EU thresholds are published here,
including Spanish ones from regional platforms, which PLACSP's open data may only
receive a month later. Award and other notices have no tender deadline; they are
dropped by the filters, not by the query, so the query only uses checked fields.
"""

from __future__ import annotations

import json
import os
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from . import http
from .config import DEMO_DIR, demo_mode

SEARCH_URL = "https://api.ted.europa.eu/v3/notices/search"
FIELDS = [
    "publication-number", "notice-title", "buyer-name", "classification-cpv",
    "deadline-receipt-tender-date-lot", "place-of-performance", "estimated-value-lot", "links",
]
LIMIT = 250  # the API's maximum page size


def build_query(cpv_prefixes: list[str], since: date) -> str:
    # TED matches CPV codes hierarchically: 72200000 also finds 72212000.
    cpvs = sorted({p.ljust(8, "0") for p in cpv_prefixes if re.fullmatch(r"\d{1,8}", p)})
    cpv_clause = " OR ".join(f"classification-cpv={c}" for c in cpvs)
    return f"buyer-country=ESP AND publication-date>={since:%Y%m%d} AND ({cpv_clause})"


def _fixture() -> Path | None:
    folder = os.environ.get("TW_FIXTURES_DIR") or (str(DEMO_DIR) if demo_mode() else None)
    if folder is None:
        return None
    path = Path(folder) / "ted.json"
    return path if path.exists() else None


def fetch(cpv_prefixes: list[str], since: date) -> dict[str, Any]:
    """Returns {"entries", "total", "truncated", "query"}."""
    query = build_query(cpv_prefixes, since)
    if (fixture := _fixture()) is not None:
        data = json.loads(fixture.read_text(encoding="utf-8"))
    else:
        data = http.post_json(SEARCH_URL, {"query": query, "fields": FIELDS, "limit": LIMIT})
    notices = data.get("notices", [])
    total = data.get("totalNoticeCount", len(notices))
    return {
        "entries": [parse_notice(n) for n in notices],
        "total": total,
        "truncated": total > len(notices),
        "query": query,
    }


def _pick_language(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for lang in ("spa", "SPA", "eng", "ENG"):
            if lang in value:
                v = value[lang]
                return "; ".join(v) if isinstance(v, list) else v
        if value:
            v = next(iter(value.values()))
            return "; ".join(v) if isinstance(v, list) else v
    return None


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(v for v in values if v))


def parse_notice(n: dict[str, Any]) -> dict[str, Any]:
    title = _pick_language(n.get("notice-title")) or ""
    # "España – Servicios TI: … – <the buyer's own title>": keep the buyer's part.
    parts = [p.strip() for p in title.split(" – ")]
    short_title = parts[-1] if len(parts) >= 3 else title

    deadlines = sorted({d[:10] for d in (n.get("deadline-receipt-tender-date-lot") or []) if d})
    values = []
    for v in n.get("estimated-value-lot") or []:
        try:
            values.append(float(v))
        except (TypeError, ValueError):
            pass
    links = n.get("links") or {}
    html = links.get("html") or {}
    pub = n.get("publication-number", "")

    return {
        "id": f"TED-{pub}",
        "source": "TED",
        "url": html.get("SPA") or html.get("ENG") or f"https://ted.europa.eu/es/notice/-/detail/{pub}",
        "updated": None,
        "file_reference": pub,
        # Contract notices have a tender deadline; award and other notices do not.
        "status": "open" if deadlines else "not_a_call_for_tenders",
        "title": short_title,
        "buyer": _pick_language(n.get("buyer-name")),
        "contract_type": None,
        "budget_eur": round(sum(values), 2) if values else None,
        "cpvs": _unique(n.get("classification-cpv") or []),
        "nuts": _unique([p for p in (n.get("place-of-performance") or []) if p != "ESP"]) or ["ES"],
        "places": [],
        "lots": [{"id": str(i + 1), "title": None, "budget_eur": v, "cpvs": []} for i, v in enumerate(values)] if len(values) > 1 else [],
        "deadline": deadlines[0] if deadlines else None,
        "procedure": None,
        "over_eu_threshold": True,
        "solvency_criteria": [],
        "requirements": [],
        "awarding_criteria": [],
        "documents": [],
    }


def since_date(last: str | None, first_run_days: int, today: date) -> date:
    """Search from the last date seen, one day back to catch late publications."""
    if last:
        return date.fromisoformat(last) - timedelta(days=1)
    return today - timedelta(days=first_run_days)
