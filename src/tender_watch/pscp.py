"""Catalonia's Plataforma de serveis de contractació pública (PSCP), open data.

Every contracting authority in Catalonia publishes there: the Generalitat, the
Barcelona metropolitan area, councils such as Sabadell, Terrassa, Mataró or
Badalona, universities... Very little of it reaches PLACSP's aggregation feed,
so it is read directly from the Generalitat's open data portal (Socrata):
dataset ybgg-dgi6, one row per tender (or per lot), updated as the tender moves
from one phase to the next.

The query asks only for tenders open for bids in the profile's CPV codes:
published since the last run, or, in a sweep (a profile's first run, then once
a week), every one still open, so that dynamic purchasing systems and framework
agreements open for years are found too.

The open data has no solvency or awarding criteria. Each candidate's full
notice does: PSCP serves it as JSON, with the minimum turnover and similar
work required in euros, whether the contract is harmonised, the awarding
criteria with their weights and the tender documents.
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
# The full notice of one publication, as the PSCP website loads it.
DETAIL_URL = "https://contractaciopublica.cat/portal-api/documents-publicacio/json/{id}"
SWEEP_DAYS = 7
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


def build_where(cpv_prefixes: list[str], since: date | None, today: date) -> str:
    """Calls for tenders still open in these CPV codes; published since `since`,
    or whenever (a sweep) if it is None."""
    cpvs = sorted({c for c in cpv_prefixes if re.fullmatch(r"\d{1,8}", c)})
    cpv_clause = " OR ".join(f"starts_with(codi_cpv, '{c}')" for c in cpvs)
    return (f"fase_publicacio = '{CALL_FOR_TENDERS}'"
            + (f" AND data_publicacio_anunci >= '{since:%Y-%m-%d}T00:00:00'" if since else "")
            + f" AND termini_presentacio_ofertes >= '{today:%Y-%m-%d}T00:00:00'"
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


def fetch(cpv_prefixes: list[str], since: date | None, today: date) -> dict[str, Any]:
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
    """One tender per publication: rows of the same tender's lots come together.
    Lots can have their own internal ids (a dynamic purchasing system's
    categories do), so rows are joined by the publication number of their link;
    the tender keeps the first row's internal id."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        key = (publication_id(_url(row.get("enllac_publicacio")))
               or row.get("id_intern") or f"{row.get('codi_organ')}|{row.get('codi_expedient')}")
        groups.setdefault(key, []).append(row)
    out = []
    for key, group_rows in groups.items():
        first = group_rows[0]
        out.append(parse(first.get("id_intern") or key, group_rows))
    return out


STANDING = [
    ("dynamic_purchasing_system", r"sistema dinamic d.adquisicio|sistema dinamico de adquisicion|\bsda\b"),
    ("framework_agreement", r"acord marc|acuerdo marco"),
]


def standing_kind(text: str) -> str | None:
    """A dynamic purchasing system or framework agreement: open to join for months or years."""
    clean = _key(text)
    return next((kind for kind, pattern in STANDING if re.search(pattern, clean)), None)


def publication_id(url: str | None) -> str | None:
    """The publication number at the end of a PSCP notice link, e.g. .../300946888."""
    match = re.search(r"/(\d{5,12})/?$", url or "")
    return match.group(1) if match else None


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
    url = _url(first.get("enllac_publicacio"))
    estimated = _float(first.get("valor_estimat_expedient") or first.get("valor_estimat_contracte"))
    return {
        "id": f"PSCP-{key}",
        "source": "PSCP",
        "url": url,
        "publication_id": publication_id(url),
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
        "standing": standing_kind(f"{first.get('denominacio') or ''} {first.get('objecte_contracte') or ''}"),
    }


# --- The full notice ---------------------------------------------------------

def _text(value: Any, lang: str = "ca") -> str | None:
    """PSCP's multilingual values: {"ca": ..., "es": ...}."""
    if isinstance(value, dict):
        for key in (lang, "es", "ca", "en"):
            if value.get(key):
                return str(value[key])
        return None
    return str(value) if value not in (None, "") else None


def amount(text: str | None) -> float | None:
    """"333.813,89 €" -> 333813.89; None if the text is not just an amount."""
    if not text:
        return None
    match = re.fullmatch(r"\s*([\d.]+(?:,\d+)?)\s*(?:€|eur|euros)?\s*", text, re.IGNORECASE)
    if not match:
        return None
    try:
        return float(match.group(1).replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _criteria(items: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    out = []
    for item in items or []:
        required = _text(item.get("valorMinimExigit"))
        out.append({
            "kind": kind,
            "code": (item.get("criteriSolvencia") or {}).get("id"),
            "description": _text(item.get("criteriSolvencia"), "es") or _text(item.get("descripcioCriteriSolvencia")),
            "threshold": required,
            "threshold_eur": amount(required),
            "means": _text(item.get("mitjaAcreditacio"), "es"),
        })
    return out


def _awarding(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for item in items or []:
        parts = item.get("desglossament") or []
        if parts:
            for part in parts:
                out.append({
                    "description": _text(part.get("descripcioCriteri")),
                    "type": _text(part.get("tipusCriteri"), "es"),
                    "weight": _float(part.get("puntuacio")),
                    "weight_kind": "points",
                })
        else:
            out.append({"description": _text(item.get("criteri")), "type": None,
                        "weight": _float(item.get("ponderacio")), "weight_kind": "points"})
    return out


def parse_detail(doc: dict[str, Any]) -> dict[str, Any]:
    """The facts of the full notice that the open data lacks."""
    pub = doc.get("publicacio") or {}
    basic = pub.get("dadesBasiquesPublicacio") or {}
    data = pub.get("dadesPublicacio") or {}
    lots = pub.get("dadesPublicacioLot") or []
    several = len(lots) > 1
    solvency, awarding, classification, requirements = [], [], [], []
    for i, lot in enumerate(lots, 1):
        tag = {"lot": str(i)} if several else {}
        solvency += [{**c, **tag} for c in _criteria(lot.get("solvenciesEconomiques"), "financial")]
        solvency += [{**c, **tag} for c in _criteria(lot.get("solvenciesTecniques"), "technical")]
        awarding += [{**a, **tag} for a in _awarding(lot.get("criterisAdjudicacio"))]
        for c in lot.get("classificacionsEmpresarials") or []:
            classification.append({**tag, "classification": _text(c) if not isinstance(c, dict) else
                                   " ".join(str(v) for v in c.values() if isinstance(v, (str, int)))})
        if lot.get("reservaSocial"):
            requirements.append("Contrato reservado (reserva social)" + (f", lote {i}" if several else ""))
    documents = []
    for key, kind in (("plecsDeClausulesAdministratives", "administrative_clauses"),
                      ("plecsDePrescripcionsTecniques", "technical_specifications")):
        for lang_docs in (data.get(key) or {}).values():
            for d in lang_docs or []:
                documents.append({"kind": kind, "name": d.get("titol"), "url": None})
    languages = [lang for lang, ok in (data.get("seleccioLlenguesRedactarOfertes") or {}).items() if ok]
    first = lots[0] if lots else {}
    return {
        "harmonised": data.get("contracteHarmonitzat"),
        "estimated_value_eur": _float(data.get("valorEstimatContracte")),
        "budget_eur": _float(data.get("pressupostLicitacio")),
        "solvency_criteria": solvency,
        "awarding_criteria": awarding,
        "classification_required": classification,
        "requirements": requirements,
        "documents": documents,
        "bid_languages": languages,
        "final_guarantee_eur": _float(first.get("importGarantiaDefinitiva")) if first.get("garantiaDefinitiva") else None,
        "unit_prices": first.get("preuUnitari"),
        "submission": _text(basic.get("descripcioAltres")),
        "procedure_type": _text(basic.get("tipusPublicacioExpedient")),
    }


def fetch_detail(pub_id: str) -> dict[str, Any] | None:
    """The full notice, parsed; None in the demo or tests when there is no saved copy."""
    if not re.fullmatch(r"\d{5,12}", pub_id or ""):
        return None
    folder = os.environ.get("TW_FIXTURES_DIR") or (str(DEMO_DIR) if demo_mode() else None)
    if folder is not None:
        path = Path(folder) / f"pscp-detail-{pub_id}.json"
        return parse_detail(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else None
    return parse_detail(json.loads(http.get(DETAIL_URL.format(id=pub_id)).decode("utf-8")))


def enrich(t: dict[str, Any]) -> bool:
    """Adds the full notice's facts to a PSCP tender. Returns whether it could."""
    detail = fetch_detail(t.get("publication_id") or "")
    if detail is None:
        return False
    for key in ("solvency_criteria", "awarding_criteria", "requirements", "documents"):
        if detail[key]:
            t[key] = detail[key]
    for key in ("harmonised", "classification_required", "bid_languages", "final_guarantee_eur",
                "unit_prices", "submission"):
        t[key] = detail[key]
    t["over_eu_threshold"] = detail["harmonised"]
    if t.get("estimated_value_eur") is None:
        t["estimated_value_eur"] = detail["estimated_value_eur"]
    if detail["procedure_type"] and t.get("standing") is None:
        t["standing"] = standing_kind(detail["procedure_type"])
    return True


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

    python -m tender_watch.pscp --check [--days 7 | --open] [--all-cpv]

    Tenders open for bids published in the last days (or, with --open, every
    one still open): how many, from which of Catalonia's main buyers, and, for
    the active profile, how many pass its filters and which, with their
    solvency check against the profile.
    """
    import argparse
    from collections import Counter

    from . import filters, solvency
    from .config import load_profile, load_settings

    parser = argparse.ArgumentParser(prog="python -m tender_watch.pscp", description=_main.__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", required=True)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--open", action="store_true", help="every tender still open, whenever it was published")
    parser.add_argument("--all-cpv", action="store_true", help="count every open tender, not only the profile's CPV codes")
    args = parser.parse_args(argv)

    settings = load_settings()
    profile = load_profile(settings["profile"])
    today = date.today()
    cpvs = [] if args.all_cpv else [str(c) for c in profile["filters"]["cpv_include"]]
    res = fetch(cpvs, None if args.open else today - timedelta(days=args.days), today)
    entries = res["entries"]
    print(f"Profile: {settings['profile']}\nQuery: {res['where']}\n")
    window = "still open, whenever published" if args.open else f"published in the last {args.days} days"
    print(f"PSCP: {len(entries)} tenders open for bids, {window}"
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
    print(f"\n{len(kept)} would go to the model for assessment (deadline, buyer, title; standing; solvency):")
    for t in sorted(kept, key=lambda t: t["deadline"] or ""):
        try:
            read = enrich(t)
        except http.SourceError:
            read = False
        checks = solvency.check(t, profile, today)
        verdict = (", ".join(f"{r['result']} {r['required_eur']:,.0f}€" for r in checks)
                   or ("no thresholds in euros in the notice" if read else "full notice unavailable"))
        standing = f"  [{t['standing']}]" if t.get("standing") else ""
        print(f"  {t['deadline'] or '?':16}  {(t['buyer'] or '')[:36]:36}  {(t['title'] or '')[:60]}{standing}")
        print(f"  {'':16}  solvency: {verdict}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
