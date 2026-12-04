"""The tracking list: an Excel file the team works in.

The agent adds new tenders and keeps the official facts up to date (deadline,
budget, official status). The team's columns (status, owner, notes) are never
written by the agent after the row is created. If the file is open in Excel and
cannot be saved, the changes wait in a pending file and are applied next time.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .config import demo_mode, home_dir

# (key, Spanish header, English header, owner)
COLUMNS = [
    ("id", "ID", "ID", "agent"),
    ("source", "Fuente", "Source", "agent"),
    ("title", "Título", "Title", "agent"),
    ("buyer", "Órgano de contratación", "Contracting authority", "agent"),
    ("budget_eur", "Importe sin IVA (€)", "Budget excl. VAT (€)", "agent"),
    ("deadline", "Plazo", "Deadline", "agent"),
    ("official_status", "Estado oficial", "Official status", "agent"),
    ("fit", "Encaje", "Fit", "agent"),
    ("reason", "Motivo", "Why", "agent"),
    ("url", "Enlace", "Link", "agent"),
    ("found", "Encontrada", "Found", "agent"),
    ("team_status", "Estado", "Status", "team"),
    ("owner", "Responsable", "Owner", "team"),
    ("notes", "Notas", "Notes", "team"),
]
KEYS = [c[0] for c in COLUMNS]
AGENT_KEYS = {c[0] for c in COLUMNS if c[3] == "agent"}

LABELS = {
    "es": {
        "fit": {"high": "Alta", "medium": "Media", "low": "Baja", "none": "Ninguna", "not_assessed": "Sin evaluar"},
        "official": {"open": "Abierta", "evaluation": "En evaluación", "awarded": "Adjudicada",
                     "resolved": "Resuelta", "cancelled": "Anulada", "prior_notice": "Anuncio previo"},
        "team": ["Nueva", "Interesa", "Descartada", "Preparando oferta", "Presentada"],
        "sheet": "Seguimiento",
    },
    "en": {
        "fit": {"high": "High", "medium": "Medium", "low": "Low", "none": "None", "not_assessed": "Not assessed"},
        "official": {"open": "Open", "evaluation": "Under evaluation", "awarded": "Awarded",
                     "resolved": "Resolved", "cancelled": "Cancelled", "prior_notice": "Prior notice"},
        "team": ["New", "Interested", "Discarded", "Preparing bid", "Submitted"],
        "sheet": "Tracking",
    },
}


def tracker_file(profile: str) -> Path:
    prefix = "demo-" if demo_mode() else ""
    return home_dir() / "tracking" / f"{prefix}{profile}.xlsx"


def _pending_file(profile: str) -> Path:
    prefix = "demo-" if demo_mode() else ""
    return home_dir() / "state" / f"{prefix}{profile}-tracker-pending.json"


def _new_workbook(language: str) -> Workbook:
    labels = LABELS[language]
    wb = Workbook()
    ws = wb.active
    ws.title = labels["sheet"]
    header_col = 1 if language == "es" else 2
    ws.append([c[header_col] for c in COLUMNS])
    team_fill = PatternFill("solid", fgColor="FFF2CC")
    for i, col in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=i)
        cell.font = Font(bold=True)
        if col[3] == "team":
            cell.fill = team_fill  # the team's columns, highlighted
    ws.freeze_panes = "A2"
    widths = {"title": 60, "buyer": 40, "reason": 60, "url": 20, "notes": 40}
    for i, key in enumerate(KEYS, start=1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = widths.get(key, 16)
    validation = DataValidation(type="list", formula1='"' + ",".join(labels["team"]) + '"', allow_blank=True)
    ws.add_data_validation(validation)
    status_col = ws.cell(row=1, column=KEYS.index("team_status") + 1).column_letter
    validation.add(f"{status_col}2:{status_col}5000")
    return wb


def _open(profile: str, language: str) -> Workbook:
    path = tracker_file(profile)
    return load_workbook(path) if path.exists() else _new_workbook(language)


def read_rows(profile: str, language: str) -> list[dict[str, Any]]:
    path = tracker_file(profile)
    if not path.exists():
        return []
    ws = load_workbook(path, read_only=True).active
    rows = []
    for values in ws.iter_rows(min_row=2, values_only=True):
        if values and values[0]:
            rows.append(dict(zip(KEYS, values)))
    return rows


def _row_for(t: dict[str, Any], fit: str, reason: str, found: str, language: str) -> list[Any]:
    labels = LABELS[language]
    values = {
        "id": t["id"],
        "source": t["source"],
        "title": t["title"],
        "buyer": t.get("buyer"),
        "budget_eur": t.get("budget_eur"),
        "deadline": t.get("deadline"),
        "official_status": labels["official"].get(t["status"], t["status"]),
        "fit": labels["fit"].get(fit, fit),
        "reason": reason,
        "url": t.get("url"),
        "found": found,
        "team_status": labels["team"][0],
        "owner": None,
        "notes": None,
    }
    return [values[k] for k in KEYS]


def apply(profile: str, language: str, new_rows: list[tuple[dict[str, Any], str, str, str]],
          updates: list[dict[str, Any]]) -> dict[str, Any]:
    """new_rows: (tender, fit, reason, found_date). updates: tenders with fresh official facts."""
    pending_path = _pending_file(profile)
    pending = json.loads(pending_path.read_text(encoding="utf-8")) if pending_path.exists() else {"new": [], "updates": []}
    pending["new"] += [[t, fit, reason, found] for t, fit, reason, found in new_rows]
    pending["updates"] += updates

    wb = _open(profile, language)
    ws = wb.active
    existing = {ws.cell(row=r, column=1).value: r for r in range(2, ws.max_row + 1)}
    labels = LABELS[language]
    added = updated = 0

    for t, fit, reason, found in pending["new"]:
        if t["id"] in existing:
            continue
        ws.append(_row_for(t, fit, reason, found, language))
        existing[t["id"]] = ws.max_row
        url_cell = ws.cell(row=ws.max_row, column=KEYS.index("url") + 1)
        if t.get("url"):
            url_cell.hyperlink = t["url"]
            url_cell.style = "Hyperlink"
        added += 1

    for t in pending["updates"]:
        row = existing.get(t["id"])
        if row is None:
            continue
        for key, value in (("deadline", t.get("deadline")), ("budget_eur", t.get("budget_eur")),
                           ("official_status", labels["official"].get(t["status"], t["status"]))):
            if key in AGENT_KEYS and value is not None:
                ws.cell(row=row, column=KEYS.index(key) + 1, value=value)
        updated += 1

    path = tracker_file(profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        wb.save(path)
    except PermissionError:
        pending_path.parent.mkdir(parents=True, exist_ok=True)
        pending_path.write_text(json.dumps(pending, ensure_ascii=False), encoding="utf-8")
        return {"saved": False, "path": str(path), "waiting": len(pending["new"]) + len(pending["updates"])}
    pending_path.unlink(missing_ok=True)
    return {"saved": True, "path": str(path), "added": added, "updated": updated}
