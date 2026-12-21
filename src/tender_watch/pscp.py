"""Catalonia's Plataforma de serveis de contractació pública (PSCP), open data.

Every contracting authority in Catalonia publishes there: the Generalitat, the
Barcelona metropolitan area, councils such as Sabadell, Terrassa, Mataró or
Badalona, universities... Very little of it reaches PLACSP's aggregation feed,
so it is read directly from the Generalitat's open data portal (Socrata):
dataset ybgg-dgi6, one row per tender (or per lot), updated as the tender moves
from one phase to the next.

The query asks only for tenders open for bids, published since the last run,
in the profile's CPV codes. This data has no solvency or awarding criteria: they
are in the notice, which each tender links to.
"""

from __future__ import annotations

import json
import os
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from . import http
from .config import DEMO_DIR, demo_mode

HOST = "analisi.transparenciacatalunya.cat"
DATASET = "ybgg-dgi6"
API_URL = f"https://{HOST}/resource/{DATASET}.json"
PAGE = 1000
MAX_PAGES = 5

CALL_FOR_TENDERS = "Anunci de licitació"
STATUS = {
    "anunci previ": "prior_notice",
    "anunci de licitacio": "open",
    "expedient en avaluacio": "evaluation",
    "adjudicacio": "awarded",
    "formalitzacio": "resolved",
    "anul·lacio": "cancelled",
    "anul.lacio": "cancelled",
    "desert": "cancelled",
}
PROCEDURE = {
    "obert": "open",
    "obert simplificat": "open_simplified",
    "obert simplificat abreujat": "open_simplified",
    "obert simplificat sumari": "open_simplified",
    "restringit": "restricted",
    "negociat amb publicitat": "negotiated_with_publicity",
    "negociat sense publicitat": "negotiated_without_publicity",
    "dialeg competitiu": "competitive_dialogue",
}
CONTRACT_TYPE = {"serveis": "services", "subministraments": "supplies", "obres": "works"}


def _key(text: str | None) -> str:
    """Lowercase, without the accents that change between sources."""
    table = str.maketrans("àáèéíìòóúùïüç", "aaeeiioouuiuc")
    return " ".join((text or "").lower().translate(table).split())


def _float(value: Any) -> float | None:
    try:
        return round(float(value), 2) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _url(value: Any) -> str | None:
    if isinstance(value, dict):
        return value.get("url")
    return value if isinstance(value, str) else None


def _cpvs(value: Any) -> list[str]:
    """"85121270-6" -> "85121270" (without the check digit)."""
    return list(dict.fromkeys(re.findall(r"\d{8}", str(value or ""))))


def build_where(cpv_prefixes: list[str], since: date, today: date) -> str:
    cpvs = sorted({c for c in cpv_prefixes if re.fullmatch(r"\d{1,8}", c)})
    cpv_clause = " OR ".join(f"starts_with(codi_cpv, '{c}')" for c in cpvs)
    return (f"fase_publicacio = '{CALL_FOR_TENDERS}'"
            f" AND data_publicacio_anunci >= '{since:%Y-%m-%d}T00:00:00'"
            f" AND termini_presentacio_ofertes >= '{today:%Y-%m-%d}T00:00:00'"
            + (f" AND ({cpv_clause})" if cpv_clause else ""))


def _fixture() -> Path | None:
    """The demo's (or the tests') data instead of the network; a missing file means no rows."""
    folder = os.environ.get("TW_FIXTURES_DIR") or (str(DEMO_DIR) if demo_mode() else None)
    return None if folder is None else Path(folder) / "pscp.json"


def query(where: str, offset: int = 0, limit: int = PAGE) -> list[dict[str, Any]]:
    params = {"$where": where, "$order": "data_publicacio_anunci DESC, id_intern",
              "$limit": str(limit), "$offset": str(offset)}
    data = json.loads(http.get(f"{API_URL}?{urlencode(params)}").decode("utf-8"))
    if not isinstance(data, list):
        raise http.SourceError(f"{HOST} gave an unexpected answer: {str(data)[:200]}")
    return data


def fetch(cpv_prefixes: list[str], since: date, today: date) -> dict[str, Any]:
    """Returns {"entries", "rows", "truncated", "where"}."""
    where = build_where(cpv_prefixes, since, today)
    if (fixture := _fixture()) is not None:
        rows = json.loads(fixture.read_text(encoding="utf-8")) if fixture.exists() else []
        truncated = False
    else:
        rows = []
        truncated = True
        for page in range(MAX_PAGES):
            batch = query(where, offset=page * PAGE)
            rows += batch
            if len(batch) < PAGE:
                truncated = False
                break
    return {"entries": group(rows), "rows": len(rows), "truncated": truncated, "where": where}


def group(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One tender per publication: rows of the same tender's lots come together."""
    by_id: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        key = row.get("id_intern") or f"{row.get('codi_organ')}|{row.get('codi_expedient')}"
        by_id.setdefault(key, []).append(row)
    return [parse(key, group_rows) for key, group_rows in by_id.items()]


def _lot_title(row: dict[str, Any]) -> str | None:
    for key in ("descripcio_lot", "objecte_lot", "denominacio_lot", "titol_lot"):
        if row.get(key):
            return row[key]
    return None


def parse(key: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    first = rows[0]
    deadline = first.get("termini_presentacio_ofertes")
    procedure = _key(first.get("procediment"))
    phase = _key(first.get("fase_publicacio"))
    cpvs: list[str] = []
    for row in rows:
        cpvs += [c for c in _cpvs(row.get("codi_cpv")) if c not in cpvs]
    lots = []
    if len(rows) > 1:
        for i, row in enumerate(rows, 1):
            lots.append({
                "id": str(row.get("numero_lot") or i),
                "title": _lot_title(row) or row.get("objecte_contracte"),
                "budget_eur": _float(row.get("pressupost_licitacio_sense_1") or row.get("pressupost_licitacio_sense")),
                "estimated_value_eur": _float(row.get("valor_estimat_contracte")),
                "cpvs": _cpvs(row.get("codi_cpv")),
            })
    budget = _float(first.get("pressupost_licitacio_sense"))
    estimated = _float(first.get("valor_estimat_expedient") or first.get("valor_estimat_contracte"))
    return {
        "id": f"PSCP-{key}",
        "source": "PSCP",
        "url": _url(first.get("enllac_publicacio")),
        "updated": first.get("data_publicacio_anunci"),
        "file_reference": first.get("codi_expedient"),
        "status": STATUS.get(phase, f"unknown:{first.get('fase_publicacio')}"),
        "title": first.get("denominacio") or first.get("objecte_contracte"),
        # With lots, each row's object is its lot's: they go in "lots".
        "description": (first.get("objecte_contracte")
                        if len(rows) == 1 and first.get("objecte_contracte") != first.get("denominacio") else None),
        "buyer": first.get("nom_organ"),
        "buyer_area": first.get("nom_ambit"),
        "contract_type": CONTRACT_TYPE.get(_key(first.get("tipus_contracte")), "other"),
        "budget_eur": budget,
        "estimated_value_eur": estimated,
        "cpvs": cpvs,
        "nuts": list(dict.fromkeys(r["codi_nuts"] for r in rows if r.get("codi_nuts"))) or ["ES51"],
        "places": list(dict.fromkeys(r["lloc_execucio"] for r in rows if r.get("lloc_execucio"))),
        "lots": lots,
        "deadline": f"{deadline[:10]} {deadline[11:16]}" if deadline and len(deadline) >= 16 else deadline,
        "procedure": PROCEDURE.get(procedure, f"unknown:{first.get('procediment')}") if procedure else None,
        "over_eu_threshold": None,
        "duration": [first["durada_contracte"]] if first.get("durada_contracte") else [],
        "solvency_criteria": [],
        "requirements": [],
        "awarding_criteria": [],
        "documents": [],
        "language": "cat",
        "aggregated_into_pscp": _key(first.get("es_agregada")) == "si",
    }


def since_date(last: str | None, first_run_days: int, today: date) -> date:
    if last:
        return date.fromisoformat(last) - timedelta(days=1)
    return today - timedelta(days=first_run_days)


# Buyers to look for in `--check`.
CHECK_BUYERS = [
    "Generalitat", "Area Metropolitana de Barcelona", "Ajuntament de Barcelona", "Diputacio de Barcelona",
    "Sabadell", "Terrassa", "Mataro", "Badalona", "Hospitalet", "Sant Cugat", "Granollers", "Cornella",
    "Girona", "Lleida", "Tarragona", "Reus", "Barcelona Supercomputing", "Universitat",
]


def _main(argv: list[str] | None = None) -> int:
    """Developer tool: what PSCP holds right now.

    python -m tender_watch.pscp --check [--days 7] [--all-cpv]

    Tenders open for bids published in the last days: how many, from which of
    Catalonia's main buyers, and, for the active profile, how many pass its
    filters and which.
    """
    import argparse
    from collections import Counter

    from . import filters
    from .config import load_profile, load_settings

    parser = argparse.ArgumentParser(prog="python -m tender_watch.pscp", description=_main.__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", required=True)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--all-cpv", action="store_true", help="count every open tender, not only the profile's CPV codes")
    args = parser.parse_args(argv)

    settings = load_settings()
    profile = load_profile(settings["profile"])
    today = date.today()
    cpvs = [] if args.all_cpv else [str(c) for c in profile["filters"]["cpv_include"]]
    res = fetch(cpvs, today - timedelta(days=args.days), today)
    entries = res["entries"]
    print(f"Profile: {settings['profile']}\nQuery: {res['where']}\n")
    print(f"PSCP: {len(entries)} tenders open for bids published in the last {args.days} days"
          + (" (more than the agent reads in one run)" if res["truncated"] else "") + ".")
    buyers = Counter()
    for t in entries:
        text = _key(t["buyer"])
        for name in CHECK_BUYERS:
            if _key(name) in text:
                buyers[name] += 1
    print("Buyers looked for: " + ", ".join(f"{n} {buyers[n]}" for n in CHECK_BUYERS))
    top = Counter(t["buyer"] for t in entries).most_common(10)
    print("Most active buyers: " + "; ".join(f"{b} {n}" for b, n in top))

    reasons: Counter[str] = Counter()
    kept = []
    for t in entries:
        reason, _ = filters.check(t, profile, today)
        if reason:
            reasons[reason] += 1
        else:
            kept.append(t)
    print("Discarded by the profile's filters: "
          + (", ".join(f"{r} {n}" for r, n in reasons.most_common()) or "none"))
    print(f"\n{len(kept)} would go to the model for assessment:")
    for t in sorted(kept, key=lambda t: t["deadline"] or ""):
        print(f"  {t['deadline'] or '?':16}  {(t['buyer'] or '')[:40]:40}  {(t['title'] or '')[:70]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
