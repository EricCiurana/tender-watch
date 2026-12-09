"""Tenders Electronic Daily (TED), the EU's procurement journal: Search API v3.

Anonymous, no key. Only tenders above the EU thresholds are published here,
including Spanish ones from regional platforms, which PLACSP's open data may only
receive a month later. Award and other notices have no tender deadline; they are
dropped by the filters, not by the query, so the query only uses checked fields.

The full notice comes from the same search call, as extra eForms fields: the
notice's XML link on the TED website answers automated clients with an empty
"202 Accepted" (see docs/DECISIONS.md, 014).
"""

from __future__ import annotations

import json
import os
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from . import http
from .dedup import placsp_link_id
from .config import DEMO_DIR, demo_mode

SEARCH_URL = "https://api.ted.europa.eu/v3/notices/search"
FIELDS = [
    # What v0.1 already read
    "publication-number", "notice-title", "buyer-name", "classification-cpv", "place-of-performance", "links",
    "deadline-receipt-tender-date-lot", "deadline-receipt-tender-time-lot",
    # The full notice (checked against the API on 2026-12-04)
    "notice-type", "procedure-type",
    "estimated-value-proc", "estimated-value-cur-proc", "estimated-value-lot", "estimated-value-cur-lot",
    "identifier-lot", "title-lot", "description-lot", "title-proc", "description-proc",
    "selection-criterion-lot", "selection-criterion-description-lot",
    "award-criterion-type-lot", "award-criterion-name-lot", "award-criterion-description-lot",
    "award-criterion-number-lot", "award-criterion-number-weight-lot",
    "document-url-lot", "contract-duration-period-lot", "duration-period-unit-lot",
]
LIMIT = 250  # the API's maximum page size
DESCRIPTION_LIMIT = 800

# eForms procedure-type codes, mapped to the names used by the profile.
# Anything else is kept as "unknown:<code>", which passes with a warning.
PROCEDURE = {
    "open": "open",
    "restricted": "restricted",
    "neg-w-call": "negotiated_with_publicity",
    "neg-wo-call": "negotiated_without_publicity",
    "comp-dial": "competitive_dialogue",
}
UNITS = {"DAY": ("day", "days"), "WEEK": ("week", "weeks"), "MONTH": ("month", "months"), "YEAR": ("year", "years")}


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


MAX_PAGES = 4  # 1,000 notices: far more than a few days of Spanish IT tenders


def search(query: str, limit: int = LIMIT, page: int = 1) -> dict[str, Any]:
    return http.post_json(SEARCH_URL, {"query": query, "fields": FIELDS, "limit": limit, "page": page})


def fetch(cpv_prefixes: list[str], since: date) -> dict[str, Any]:
    """Returns {"entries", "total", "truncated", "query"}."""
    query = build_query(cpv_prefixes, since)
    if (fixture := _fixture()) is not None:
        data = json.loads(fixture.read_text(encoding="utf-8"))
    else:
        data = search(query)
    notices = list(data.get("notices", []))
    total = data.get("totalNoticeCount", len(notices))
    page = 1
    # After some days without running there can be more than one page.
    while fixture is None and len(notices) < total and page < MAX_PAGES:
        page += 1
        try:
            more = search(query, page=page).get("notices", [])
        except http.SourceError:
            break  # keep what was read; the output says it is incomplete
        if not more:
            break
        have = {n.get("publication-number") for n in notices}
        notices.extend(n for n in more if n.get("publication-number") not in have)
    return {
        "entries": [parse_notice(n) for n in notices],
        "total": total,
        "truncated": total > len(notices),
        "query": query,
    }


# --- Reading the fields ------------------------------------------------------

def _texts(value: Any) -> list[str]:
    """A multilingual field as a list, in Spanish if there is Spanish."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    if isinstance(value, dict) and value:
        for lang in ("spa", "SPA", "eng", "ENG"):
            if lang in value:
                return _texts(value[lang])
        return _texts(next(iter(value.values())))
    return []


def _pick_language(value: Any) -> str | None:
    texts = _texts(value)
    return "; ".join(texts) if texts else None


def _list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _unique(values: list[Any]) -> list[Any]:
    return list(dict.fromkeys(v for v in values if v))


def _aligned(*lists: list[Any]) -> bool:
    """Lot fields are parallel lists; use them together only if they line up."""
    return len({len(x) for x in lists}) == 1


def _clip(text: str | None, limit: int = DESCRIPTION_LIMIT) -> str | None:
    if text and len(text) > limit:
        return text[:limit] + "…"
    return text


def _deadline(n: dict[str, Any]) -> str | None:
    dates = _list(n.get("deadline-receipt-tender-date-lot"))
    times = _list(n.get("deadline-receipt-tender-time-lot"))
    if not dates:
        return None
    pairs = []
    for i, d in enumerate(dates):
        if not d:
            continue
        t = times[i] if len(times) == len(dates) else (times[0] if len(set(times)) == 1 else None)
        pairs.append((d[:10], t[:5] if t else None))
    if not pairs:
        return None
    day, hour = min(pairs, key=lambda p: (p[0], p[1] or "99:99"))
    return f"{day} {hour}" if hour else day


def _estimated_value(n: dict[str, Any]) -> float | None:
    """The whole procedure's estimated value in euros (without VAT, with
    extensions and options), or the sum of its lots."""
    if (cur := n.get("estimated-value-cur-proc")) in (None, "EUR"):
        value = _float(n.get("estimated-value-proc"))
        if value is not None:
            return round(value, 2)
    lot_values = [_float(v) for v in _list(n.get("estimated-value-lot"))]
    currencies = set(_list(n.get("estimated-value-cur-lot")))
    if lot_values and all(v is not None for v in lot_values) and currencies <= {"EUR"} and cur in (None, "EUR"):
        return round(sum(lot_values), 2)
    return None


def _lots(n: dict[str, Any]) -> list[dict[str, Any]]:
    ids = _list(n.get("identifier-lot"))
    if len(ids) < 2:
        return []  # a single lot is the whole tender
    titles = _texts(n.get("title-lot"))
    values = [_float(v) for v in _list(n.get("estimated-value-lot"))]
    currencies = set(_list(n.get("estimated-value-cur-lot")))
    return [{
        "id": lot_id,
        "title": titles[i] if _aligned(ids, titles) else None,
        "budget_eur": None,
        "estimated_value_eur": values[i] if _aligned(ids, values) and currencies <= {"EUR"} else None,
        "cpvs": [],
    } for i, lot_id in enumerate(ids)]


def _selection(n: dict[str, Any]) -> list[dict[str, Any]]:
    codes = _list(n.get("selection-criterion-lot"))
    descriptions = _texts(n.get("selection-criterion-description-lot"))
    if not _aligned(codes, descriptions):
        descriptions = [None] * len(codes)
    out = []
    for code, description in dict.fromkeys(zip(codes, descriptions)):  # lots repeat them
        kind = ("financial" if str(code).startswith("slc-stand") else
                "technical" if str(code).startswith("slc-abil") else
                "suitability" if str(code).startswith("slc-suit") else "other")
        # TED gives what is asked for, not the threshold: that is in the tender documents.
        out.append({"kind": kind, "code": code, "description": description, "threshold": None})
    return out


def _awarding(n: dict[str, Any]) -> list[dict[str, Any]]:
    types = _list(n.get("award-criterion-type-lot"))
    names = _texts(n.get("award-criterion-name-lot"))
    descriptions = _texts(n.get("award-criterion-description-lot"))
    numbers = _list(n.get("award-criterion-number-lot"))
    weights = _list(n.get("award-criterion-number-weight-lot"))
    count = max(len(types), len(descriptions))
    out = []
    for i in range(count):
        description = descriptions[i] if len(descriptions) == count else None
        name = names[i] if len(names) == count else None
        out.append({
            "description": " – ".join(x.rstrip(". ") for x in (name, description) if x) or None,
            "type": types[i] if len(types) == count else None,  # quality, price or cost
            "weight": _float(numbers[i]) if len(numbers) == count else None,
            "weight_kind": weights[i] if len(weights) == count else None,  # e.g. poi-exa: points, per-exa: %
        })
    return out


def _durations(n: dict[str, Any]) -> list[str]:
    out = []
    for period in _list(n.get("contract-duration-period-lot")):
        if not isinstance(period, dict):
            continue
        value, unit = period.get("value"), str(period.get("unit") or "").upper()
        if value and unit in UNITS:
            out.append(f"{value} {UNITS[unit][0] if str(value) == '1' else UNITS[unit][1]}")
    return _unique(out)


def parse_notice(n: dict[str, Any]) -> dict[str, Any]:
    pub = n.get("publication-number", "")
    title = _pick_language(n.get("title-proc"))
    if not title:
        # "España – Servicios TI: … – <the buyer's own title>": keep the buyer's part.
        full = _pick_language(n.get("notice-title")) or ""
        parts = [p.strip() for p in full.split(" – ")]
        title = parts[-1] if len(parts) >= 3 else full
    description = _pick_language(n.get("description-proc"))
    if description and description.strip() == title.strip():
        description = None

    deadline = _deadline(n)
    notice_type = n.get("notice-type")
    # Contract notices have a tender deadline; award and other notices do not.
    is_call = bool(deadline) and not str(notice_type or "").startswith("can-")
    places = _list(n.get("place-of-performance"))
    documents = _unique(_list(n.get("document-url-lot")))
    procedure_code = n.get("procedure-type")
    links = n.get("links") or {}
    html = links.get("html") or {}
    pdf = (links.get("pdf") or {}).get("SPA")

    return {
        "id": f"TED-{pub}",
        "source": "TED",
        "url": html.get("SPA") or html.get("ENG") or f"https://ted.europa.eu/es/notice/-/detail/{pub}",
        "updated": None,
        "file_reference": pub,
        "notice_type": notice_type,
        "status": "open" if is_call else "not_a_call_for_tenders",
        "title": title,
        "description": _clip(description),
        "buyer": _pick_language(n.get("buyer-name")),
        "contract_type": None,
        # TED has the estimated value (with extensions and options), not the
        # budget without VAT that PLACSP gives: see filters.py.
        "budget_eur": None,
        "estimated_value_eur": _estimated_value(n),
        "cpvs": _unique(_list(n.get("classification-cpv"))),
        "nuts": _unique([p for p in places if p not in ("ESP", "anyw")]) or ["ES"],
        "places": ["anywhere"] if "anyw" in places else [],
        "lots": _lots(n),
        "deadline": deadline,
        "procedure": PROCEDURE.get(procedure_code, f"unknown:{procedure_code}") if procedure_code else None,
        "over_eu_threshold": True,
        "duration": _durations(n),
        "solvency_criteria": _selection(n),
        "requirements": [],
        "awarding_criteria": _awarding(n),
        "documents": ([{"kind": "tender_documents", "name": None, "url": u} for u in documents]
                      + ([{"kind": "notice_pdf", "name": f"{pub}.pdf", "url": pdf}] if pdf else [])),
        "placsp_link_id": next((i for i in map(placsp_link_id, documents) if i), None),
    }


def since_date(last: str | None, first_run_days: int, today: date) -> date:
    """Search from the last date seen, one day back to catch late publications."""
    if last:
        return date.fromisoformat(last) - timedelta(days=1)
    return today - timedelta(days=first_run_days)


def _main(argv: list[str] | None = None) -> int:
    """Developer tool: save the API's answer for some notices, to update test data.

    python -m tender_watch.ted 757070-2026 756468-2026 --out samples/ted-full.json
    """
    import argparse

    parser = argparse.ArgumentParser(prog="python -m tender_watch.ted", description=_main.__doc__)
    parser.add_argument("publication_numbers", nargs="+", help="e.g. 757070-2026")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    numbers = [p for p in args.publication_numbers if re.fullmatch(r"\d{1,8}-\d{4}", p)]
    if len(numbers) != len(args.publication_numbers):
        parser.error("publication numbers look like 757070-2026")
    query = " OR ".join(f"publication-number={p}" for p in numbers)
    data = search(query, limit=len(numbers))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(data.get('notices', []))} notices -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
