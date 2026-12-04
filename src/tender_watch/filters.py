"""The exact criteria, applied in code before the model sees anything.

Each tender either passes or gets one reason why not, so the report can say
how many were discarded and why. When a fact is missing (no budget, an unknown
procedure code), the tender passes with a warning: missing a real opportunity
costs more than reading one extra card.
"""

from __future__ import annotations

from datetime import date
from typing import Any


def relevant_cpvs(cpvs: list[str], include: list[str], exclude: list[str]) -> list[str]:
    return [
        c for c in cpvs
        if any(c.startswith(p) for p in include) and not any(c.startswith(p) for p in exclude)
    ]


def check(t: dict[str, Any], profile: dict[str, Any], today: date) -> tuple[str | None, list[str]]:
    """Returns (reason it was discarded, or None; warnings)."""
    f = profile["filters"]
    warnings: list[str] = []

    if t["status"] != "open":
        return "not_open", warnings

    if not t.get("deadline"):
        warnings.append("deadline_unknown")
    else:
        days_left = (date.fromisoformat(t["deadline"][:10]) - today).days
        if days_left < f.get("min_days_to_deadline", 0):
            return "deadline_too_close", warnings

    if not relevant_cpvs(t["cpvs"], [str(c) for c in f["cpv_include"]], [str(c) for c in f.get("cpv_exclude", [])]):
        return "cpv", warnings

    regions = [str(r) for r in f["regions_nuts"]]
    if t["nuts"] and not any(n.startswith(r) for n in t["nuts"] for r in regions):
        return "region", warnings
    if not t["nuts"]:
        warnings.append("place_unknown")

    budget = f.get("budget_eur") or {}
    amount = t.get("budget_eur")
    if amount is None:
        warnings.append("budget_unknown")
    else:
        lot_amounts = [lot["budget_eur"] for lot in t.get("lots", []) if lot.get("budget_eur")]
        # A tender with lots fits if the whole or any single lot is within range.
        candidates = [amount] + lot_amounts
        lo, hi = budget.get("min", 0), budget.get("max")
        if not any(a >= lo and (hi is None or a <= hi) for a in candidates):
            return "budget", warnings

    accepted = set(f.get("procedures") or [])
    procedure = t.get("procedure")
    if procedure is None or procedure.startswith("unknown:"):
        warnings.append("procedure_unknown")
    elif accepted and procedure not in accepted:
        return "procedure", warnings

    return None, warnings
