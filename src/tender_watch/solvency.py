"""Does the company meet a tender's solvency thresholds? Checked in code.

Only where the tender gives a threshold in euros (PSCP's full notice, PLACSP)
and the profile says what the company can prove. The answer is a fact for the
model to explain, not a filter: a company that falls short can still bid with
another company's capacities (art. 75 LCSP) or in a joint venture (UTE).

- Annual turnover: the best of the years in `solvency.annual_turnover_eur`
  (the law looks at the best of the last three). An empty mapping means none.
- Similar work: `solvency.similar_work_best_year_eur` (the amount of similar
  work in the best of the last three years, which is what the law measures),
  or else `largest_similar_contract_eur`, which can only show that the
  threshold is met, not that it is not. null means no record.
- Spanish contracts not subject to harmonised regulation cannot require a
  record of similar work from a company less than five years old (arts. 89.1.h
  and 90.4 LCSP): that criterion is then reported as not applicable.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from .dedup import normalise

TURNOVER = re.compile(r"volum anual de negocis|volumen anual de negocios|cifra anual de negocio|"
                      r"annual (volume of business|turnover)|volumen de negocios")
SIMILAR_WORK = re.compile(r"mateixa naturalesa|misma naturaleza|similar naturaleza|same nature|"
                          r"serveis o treballs efectuats|servicios o trabajos (efectuados|realizados)|"
                          r"principales (servicios|suministros|trabajos)")


def _amount(value: Any) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _turnover(profile: dict[str, Any]) -> tuple[float | None, str]:
    solvency = profile.get("solvency") or {}
    if "annual_turnover_eur" not in solvency:
        return None, "the profile does not say"
    years = {str(k): _amount(v) for k, v in (solvency.get("annual_turnover_eur") or {}).items()}
    values = [v for v in years.values() if v is not None]
    if not values:
        return 0.0, "no turnover yet"
    best_year = max(years, key=lambda y: years[y] or 0)
    return max(values), f"best year in the profile ({best_year})"


def _similar_work(profile: dict[str, Any]) -> tuple[float | None, str, bool]:
    """(amount, basis, exact): exact is False when only the largest contract is known."""
    solvency = profile.get("solvency") or {}
    best = _amount(solvency.get("similar_work_best_year_eur"))
    if best is not None:
        return best, "similar work in the best year", True
    if "largest_similar_contract_eur" not in solvency:
        return None, "the profile does not say", True
    largest = _amount(solvency.get("largest_similar_contract_eur"))
    if largest is None:
        return 0.0, "no record of similar contracts yet", True
    return largest, "largest similar contract", False


def _new_company(profile: dict[str, Any], today: date) -> bool:
    founded = (profile.get("company") or {}).get("founded")
    return isinstance(founded, date) and (today - founded).days < 5 * 365


def check(t: dict[str, Any], profile: dict[str, Any], today: date) -> list[dict[str, Any]]:
    """One result per solvency criterion with a threshold in euros."""
    results = []
    for criterion in t.get("solvency_criteria") or []:
        required = criterion.get("threshold_eur")
        if required is None:
            required = _amount(criterion.get("threshold"))
        if required is None:
            continue
        text = normalise(f"{criterion.get('description') or ''} {criterion.get('code') or ''}")
        code = str(criterion.get("code") or "")
        base = {"criterion": criterion.get("description"), "required_eur": round(required, 2)}
        if "lot" in criterion:
            base["lot"] = criterion["lot"]
        if criterion.get("kind") == "financial" and (TURNOVER.search(text) or code == "1008218"):
            have, basis = _turnover(profile)
            exact = True
        elif criterion.get("kind") == "technical" and (SIMILAR_WORK.search(text) or code == "1008242"):
            if (t.get("harmonised") is False and t.get("source") in ("PSCP", "PLACSP")
                    and t.get("contract_type") in ("services", "supplies") and _new_company(profile, today)):
                results.append({**base, "company_eur": None, "result": "not_applicable_new_company",
                                "basis": "not harmonised, company under five years old (arts. 89.1.h, 90.4 LCSP)"})
                continue
            have, basis, exact = _similar_work(profile)
        else:
            continue
        if have is None:
            result = "unknown"
        elif have >= required:
            result = "meets"
        elif exact:
            result = "does_not_meet"
        else:
            result = "unknown"  # several smaller contracts might add up to it
        results.append({**base, "company_eur": have, "result": result, "basis": basis})
    return results
