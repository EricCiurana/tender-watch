"""Spain's Plataforma de Contratación del Sector Público (PLACSP), open data.

Two feeds, same format:
- "placsp": tenders of the contracting authorities whose profile is on PLACSP
  (the State, most regions and local authorities).
- "aggregated": tenders that regional platforms and other entities publish
  elsewhere and send to PLACSP (for example Catalonia's, with its local
  authorities). Updated daily as well.

Atom with CODICE extensions. The first page holds the newest changes (up to 500
entries); rel="next" leads to older ones. A tender appears again each time it
changes, always with the same entry id.
"""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any

from . import http
from .dedup import placsp_link_id
from .config import DEMO_DIR, demo_mode

# Hacienda's open data pages give the feeds on PLACSP's newer domain.
HOST = "contrataciondelsectorpublico.gob.es"
OLD_HOST = "contrataciondelestado.es"
FEEDS = {
    "placsp": {
        "url": f"https://{HOST}/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom",
        "label": "PLACSP",
        "id_prefix": "PLACSP-",
        "fixtures": "placsp*.atom",
    },
    "aggregated": {
        "url": f"https://{HOST}/sindicacion/sindicacion_1044/PlataformasAgregadasSinMenores.atom",
        "label": "PLACSP (plataformas agregadas)",
        "id_prefix": "PLACSP-AGR-",
        "fixtures": "aggregated*.atom",
    },
}
FEED_URL = FEEDS["placsp"]["url"]

A = "{http://www.w3.org/2005/Atom}"
CAC = "{urn:dgpe:names:draft:codice:schema:xsd:CommonAggregateComponents-2}"
CBC = "{urn:dgpe:names:draft:codice:schema:xsd:CommonBasicComponents-2}"
EXT = "{urn:dgpe:names:draft:codice-place-ext:schema:xsd:CommonAggregateComponents-2}"
EXTB = "{urn:dgpe:names:draft:codice-place-ext:schema:xsd:CommonBasicComponents-2}"

STATUS = {
    "PRE": "prior_notice", "PUB": "open", "EV": "evaluation",
    "ADJ": "awarded", "RES": "resolved", "ANUL": "cancelled",
}
# SyndicationTenderingProcessCode. Codes not listed here pass the filters with
# a warning rather than being dropped (see docs/DECISIONS.md).
PROCEDURE = {
    "1": "open", "2": "restricted", "3": "negotiated_with_publicity",
    "4": "negotiated_without_publicity", "5": "competitive_dialogue",
    "9": "open_simplified", "100": "internal_rules",
}
CONTRACT_TYPE = {"1": "supplies", "2": "services", "3": "works"}


def _fixture_pages(feed: str = "placsp") -> list[Path] | None:
    folder = os.environ.get("TW_FIXTURES_DIR") or (str(DEMO_DIR) if demo_mode() else None)
    if folder is None:
        return None
    return sorted(Path(folder).glob(FEEDS[feed]["fixtures"]))


def _read(url: str, until: str | None, budget: int, fixture_pages: list[Path] | None,
          id_prefix: str = "PLACSP-") -> tuple[list[dict[str, Any]], int, str | None, str | None]:
    """Reads pages from `url` towards older ones, keeping entries updated after
    `until`. Stops at the first page that reaches `until` (on a first run, after
    one page), at the last page, or when `budget` pages are used.
    Returns (entries, pages used, where to resume if the budget ran out, feed date)."""
    entries: list[dict[str, Any]] = []
    feed_updated = None
    pages = 0
    current: str | None = url
    while current and pages < budget:
        if fixture_pages is not None:
            if pages >= len(fixture_pages):
                return entries, pages, None, feed_updated
            xml = fixture_pages[pages].read_bytes()
        else:
            xml = http.get(current)
        pages += 1
        root = ET.fromstring(xml)
        if feed_updated is None:
            feed_updated = root.findtext(A + "updated")
        page_entries = [parse_entry(e, id_prefix) for e in root.findall(A + "entry")]
        new = [e for e in page_entries if until is None or _after(e["updated"], until)]
        entries.extend(new)
        if until is None or len(new) < len(page_entries):
            return entries, pages, None, feed_updated  # reached what was already read
        if fixture_pages is not None:
            continue  # the demo's pages are read in order
        current = next((l.get("href") for l in root.findall(A + "link") if l.get("rel") == "next"), None)
        if current:
            http.check_host(current)
    # Out of pages: resume here next time (the demo never needs to).
    return entries, pages, (current if fixture_pages is None else None), feed_updated


def fetch(since: str | None, max_pages: int, backlog: list[dict[str, str]] | None = None,
          read_after_gap: dict[str, str] | None = None, feed: str = "placsp") -> dict[str, Any]:
    """Entries updated after `since` (ISO timestamp), newest first.

    When there are more new pages than `max_pages` (PLACSP was down and then
    published days of changes at once), nothing is lost: the rest is a "backlog",
    {"url": the page to resume from, "until": the old cursor}, read in the next
    runs with the pages left after the newest changes. Backlog entries are older
    than what was already read, so an entry is skipped if a newer version of the
    same tender was read after the gap (`read_after_gap`: id -> updated).

    Returns {"entries", "feed_updated", "pages", "truncated", "newest",
    "backlog", "read_after_gap", "backlog_pages"}.
    """
    fixture_pages = _fixture_pages(feed)
    prefix = FEEDS[feed]["id_prefix"]
    entries, pages, resume, feed_updated = _read(FEEDS[feed]["url"], since, max_pages, fixture_pages, prefix)
    newest = max((e["updated"] for e in entries), key=_parse_time, default=since)

    pending = [{"url": resume, "until": since}] if resume and since else []
    pending += list(backlog or [])
    if not pending:
        return {"entries": entries, "feed_updated": feed_updated, "pages": pages, "truncated": False,
                "newest": newest, "backlog": [], "read_after_gap": {}, "backlog_pages": 0}

    after_gap = dict(read_after_gap or {})

    def remember(e: dict[str, Any]) -> None:
        if e["id"] not in after_gap or _after(e["updated"], after_gap[e["id"]]):
            after_gap[e["id"]] = e["updated"]

    for e in entries:
        remember(e)
    # The newest gap first: it was just found, and older gaps wait their turn.
    left = []
    backlog_pages = 0
    for i, gap in enumerate(pending):
        if resume and i == 0:
            left.append(gap)  # found in this run: start on it next time
            continue
        budget = max_pages - pages - backlog_pages
        if budget <= 0:
            left.append(gap)
            continue
        older, used, again, _ = _read(gap["url"], gap["until"], budget, None, prefix)
        backlog_pages += used
        for e in older:
            known = after_gap.get(e["id"])
            if known is not None and not _after(e["updated"], known):
                continue  # a newer version of this tender was already read
            entries.append(e)
            remember(e)
        if again:
            left.append({"url": again, "until": gap["until"]})
    return {"entries": entries, "feed_updated": feed_updated, "pages": pages, "truncated": bool(left),
            "newest": newest, "backlog": left, "read_after_gap": after_gap if left else {},
            "backlog_pages": backlog_pages}


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _after(value: str | None, since: str) -> bool:
    # Compare instants, not strings: the offset changes between +01:00 and +02:00.
    return value is not None and _parse_time(value) > _parse_time(since)


def _text(el: ET.Element | None, path: str) -> str | None:
    if el is None:
        return None
    value = el.findtext(path)
    return value.strip() if value and value.strip() else None


def _amount(project: ET.Element | None) -> float | None:
    if project is None:
        return None
    budget = project.find(CAC + "BudgetAmount")
    for tag in ("TaxExclusiveAmount", "EstimatedOverallContractAmount", "TotalAmount"):
        value = _text(budget, CBC + tag)
        if value:
            try:
                return float(value)
            except ValueError:
                pass
    return None


def _float(value: str | None) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(v for v in values if v))


def parse_entry(entry: ET.Element, id_prefix: str = "PLACSP-") -> dict[str, Any]:
    folder = entry.find(EXT + "ContractFolderStatus")
    project = folder.find(CAC + "ProcurementProject") if folder is not None else None
    process = folder.find(CAC + "TenderingProcess") if folder is not None else None
    terms = folder.find(CAC + "TenderingTerms") if folder is not None else None
    party = folder.find(EXT + "LocatedContractingParty") if folder is not None else None

    lots = []
    for lot in folder.findall(CAC + "ProcurementProjectLot") if folder is not None else []:
        lot_project = lot.find(CAC + "ProcurementProject")
        lots.append({
            "id": _text(lot, CBC + "ID"),
            "title": _text(lot_project, CBC + "Name"),
            "budget_eur": _amount(lot_project),
            "cpvs": _unique([c.text for c in lot_project.iter(CBC + "ItemClassificationCode")]) if lot_project is not None else [],
        })

    cpvs = _unique([c.text for c in project.iter(CBC + "ItemClassificationCode")] if project is not None else [])
    cpvs = _unique(cpvs + [c for lot in lots for c in lot["cpvs"]])
    # Places of performance only, not the addresses of buyers or winners:
    nuts = _unique([loc.findtext(CBC + "CountrySubentityCode") for loc in folder.iter(CAC + "RealizedLocation")]) if folder is not None else []
    places = _unique([loc.findtext(CBC + "CountrySubentity") for loc in folder.iter(CAC + "RealizedLocation")]) if folder is not None else []

    deadline_el = process.find(CAC + "TenderSubmissionDeadlinePeriod") if process is not None else None
    deadline_date = _text(deadline_el, CBC + "EndDate")
    deadline_time = _text(deadline_el, CBC + "EndTime")

    solvency = []
    request = terms.find(CAC + "TendererQualificationRequest") if terms is not None else None
    if request is not None:
        for kind, tag in (("technical", "TechnicalEvaluationCriteria"), ("financial", "FinancialEvaluationCriteria")):
            for crit in request.findall(CAC + tag):
                threshold = _text(crit, CBC + "ThresholdQuantity")
                solvency.append({
                    "kind": kind,
                    "code": _text(crit, CBC + "EvaluationCriteriaTypeCode"),
                    "description": _text(crit, CBC + "Description"),
                    "threshold": float(threshold) if threshold else None,
                })
        requirements = [_text(r, CBC + "Description") for r in request.findall(CAC + "SpecificTendererRequirement")]
    else:
        requirements = []

    awarding = []
    for crit in terms.iter(CAC + "AwardingCriteria") if terms is not None else []:
        weight = _text(crit, CBC + "WeightNumeric")
        awarding.append({
            "description": _text(crit, CBC + "Description"),
            "type": _text(crit, CBC + "AwardingCriteriaTypeCode"),  # OBJ: formula, SUBJ: judgement
            "weight": float(weight) if weight else None,
        })

    documents = []
    for kind, tag in (("legal", "LegalDocumentReference"), ("technical", "TechnicalDocumentReference"),
                      ("additional", "AdditionalDocumentReference")):
        for doc in folder.findall(CAC + tag) if folder is not None else []:
            documents.append({"kind": kind, "name": _text(doc, CBC + "ID"), "url": _text(doc, f".//{CBC}URI")})

    procedure_code = _text(process, CBC + "ProcedureCode")
    entry_id = (entry.findtext(A + "id") or "").rstrip("/").rsplit("/", 1)[-1]
    link = entry.find(A + "link")
    status_code = _text(folder, EXTB + "ContractFolderStatusCode")

    return {
        "id": f"{id_prefix}{entry_id}",
        "source": "PLACSP",
        "feed": "aggregated" if id_prefix != "PLACSP-" else "placsp",
        "url": link.get("href") if link is not None else None,
        "placsp_link_id": placsp_link_id(link.get("href") if link is not None else None),
        "updated": entry.findtext(A + "updated"),
        "file_reference": _text(folder, CBC + "ContractFolderID"),
        "status": STATUS.get(status_code or "", f"unknown:{status_code}"),
        "title": _text(project, CBC + "Name") or entry.findtext(A + "title"),
        "buyer": _text(party, f"{CAC}Party/{CAC}PartyName/{CBC}Name"),
        "buyer_city": _text(party, f"{CAC}Party/{CAC}PostalAddress/{CBC}CityName"),
        "contract_type": CONTRACT_TYPE.get(_text(project, CBC + "TypeCode") or "", "other"),
        "budget_eur": _amount(project),
        "estimated_value_eur": _float(_text(project.find(CAC + "BudgetAmount") if project is not None else None,
                                            CBC + "EstimatedOverallContractAmount")),
        "cpvs": cpvs,
        "nuts": nuts,
        "places": places,
        "lots": lots,
        "deadline": f"{deadline_date} {deadline_time[:5]}" if deadline_date and deadline_time else deadline_date,
        "procedure": PROCEDURE.get(procedure_code or "", f"unknown:{procedure_code}"),
        "over_eu_threshold": _text(process, CBC + "OverThresholdIndicator") == "true",
        "solvency_criteria": solvency,
        "requirements": [r for r in requirements if r],
        "awarding_criteria": awarding,
        "documents": documents,
    }


# Buyers to look for in `--check`: the Barcelona area and Catalonia's main ones.
CHECK_BUYERS = [
    "Generalitat de Catalunya", "Area Metropolitana de Barcelona", "Ajuntament de Barcelona", "Diputacio de Barcelona",
    "Sabadell", "Terrassa", "Mataro", "Badalona", "Hospitalet", "Sant Cugat", "Granollers", "Cornella", "Girona",
    "Lleida", "Tarragona", "Reus", "Barcelona Supercomputing", "Universitat",
]


def _main(argv: list[str] | None = None) -> int:
    """Developer tool: what each PLACSP feed holds right now.

    python -m tender_watch.placsp --check [--pages 2] [--find Sabadell Terrassa]

    For each feed: when it was last updated (and, for the main one, on the old
    domain too), how many entries the first pages hold and in which regions, and
    how many come from the buyers looked for (by default, Catalonia's main ones).
    """
    import argparse
    from collections import Counter

    from .dedup import normalise

    parser = argparse.ArgumentParser(prog="python -m tender_watch.placsp", description=_main.__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", required=True)
    parser.add_argument("--pages", type=int, default=2, help="pages per feed (500 entries each)")
    parser.add_argument("--find", nargs="*", default=CHECK_BUYERS, help="buyer names to count")
    args = parser.parse_args(argv)

    old = FEEDS["placsp"]["url"].replace(HOST, OLD_HOST)
    try:
        old_updated = ET.fromstring(http.get(old)).findtext(A + "updated")
    except (http.SourceError, ET.ParseError) as exc:
        old_updated = f"not readable ({exc})"
    print(f"Main feed on the old domain ({OLD_HOST}): updated {old_updated}\n")

    for feed, spec in FEEDS.items():
        print(f"== {spec['label']}\n   {spec['url']}")
        try:
            entries, pages, _, updated = _read(spec["url"], "2000-01-01T00:00:00+00:00", args.pages, None,
                                               spec["id_prefix"])
        except (http.SourceError, ET.ParseError) as exc:
            print(f"   not readable: {exc}\n")
            continue
        open_now = [e for e in entries if e["status"] == "open"]
        print(f"   updated {updated}; {len(entries)} entries in {pages} page(s), {len(open_now)} open for bids")
        if entries:
            times = sorted(e["updated"] for e in entries if e["updated"])
            print(f"   changes from {times[0][:16]} to {times[-1][:16]}")
        regions = Counter((e["nuts"][0][:4] if e["nuts"] else "?") for e in entries)
        print("   by region (NUTS 2; ES51 = Catalonia): "
              + ", ".join(f"{r} {n}" for r, n in regions.most_common(12)))
        found = Counter()
        examples: dict[str, str] = {}
        for e in entries:
            text = normalise(f"{e.get('buyer') or ''} {e.get('buyer_city') or ''}")
            for name in args.find:
                if normalise(name) in text:
                    found[name] += 1
                    examples.setdefault(name, f"{e.get('buyer')} - {(e.get('title') or '')[:60]}")
        print("   buyers looked for:")
        for name in args.find:
            line = f"     {name:32} {found[name]:4}"
            if name in examples:
                line += f"   e.g. {examples[name]}"
            print(line)
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
