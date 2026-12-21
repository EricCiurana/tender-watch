import json
from datetime import date
from pathlib import Path

import pytest

from tender_watch import pscp, solvency

TODAY = date(2026, 12, 21)
DETAIL = Path(__file__).parent / "fixtures" / "pscp-detail-300946888.json"


def icub():
    """The Institut de Cultura de Barcelona's technical office (real notice)."""
    t = {"source": "PSCP", "contract_type": "services", "publication_id": "300946888", "estimated_value_eur": None}
    detail = pscp.parse_detail(json.loads(DETAIL.read_text(encoding="utf-8")))
    t.update(harmonised=detail["harmonised"], solvency_criteria=detail["solvency_criteria"])
    return t


def profile(**solvency_fields):
    return {"company": {"founded": date(2026, 12, 21)}, "solvency": solvency_fields}


def results(t, p):
    return {r["required_eur"]: r["result"] for r in solvency.check(t, p, TODAY)}


def test_the_full_notice_gives_thresholds_in_euros():
    detail = pscp.parse_detail(json.loads(DETAIL.read_text(encoding="utf-8")))
    assert detail["harmonised"] is True and detail["estimated_value_eur"] == 278178.24
    amounts = [c["threshold_eur"] for c in detail["solvency_criteria"]]
    assert amounts == [417267.36, 333813.89, None]
    assert sum(a["weight"] for a in detail["awarding_criteria"]) == 100
    assert {d["name"] for d in detail["documents"]} == {"006_26001719 PCAP.pdf", "006_26001719 PPT.pdf"}
    assert detail["bid_languages"] == ["ca", "es", "en", "oc"] and detail["final_guarantee_eur"] == 2899.2


def test_a_new_consultant_does_not_meet_a_harmonised_contract():
    p = profile(annual_turnover_eur={}, largest_similar_contract_eur=None)
    assert results(icub(), p) == {417267.36: "does_not_meet", 333813.89: "does_not_meet"}


def test_an_established_company_meets_it():
    p = profile(annual_turnover_eur={2024: 380000, 2025: 520000}, similar_work_best_year_eur=400000)
    p["company"]["founded"] = date(2015, 3, 1)
    assert results(icub(), p) == {417267.36: "meets", 333813.89: "meets"}


def test_largest_contract_can_only_show_it_is_met():
    t = icub()
    assert results(t, profile(annual_turnover_eur={2025: 1}, largest_similar_contract_eur=400000))[333813.89] == "meets"
    assert results(t, profile(annual_turnover_eur={2025: 1}, largest_similar_contract_eur=200000))[333813.89] == "unknown"


def test_unknown_when_the_profile_does_not_say():
    assert set(results(icub(), {"company": {}, "solvency": {}}).values()) == {"unknown"}


def test_new_companies_are_exempt_from_a_record_outside_harmonised_contracts():
    t = {**icub(), "harmonised": False}
    r = results(t, profile(annual_turnover_eur={}, largest_similar_contract_eur=None))
    assert r == {417267.36: "does_not_meet", 333813.89: "not_applicable_new_company"}
    old = profile(annual_turnover_eur={}, largest_similar_contract_eur=None)
    old["company"]["founded"] = date(2010, 1, 1)
    assert results(t, old)[333813.89] == "does_not_meet"


def test_sweep_asks_for_everything_still_open():
    where = pscp.build_where(["72"], None, TODAY)
    assert "data_publicacio_anunci" not in where and "termini_presentacio_ofertes >= '2026-12-21" in where


@pytest.mark.parametrize("text,kind", [
    ("Sistema Dinàmic d'Adquisició de serveis d'innovació", "dynamic_purchasing_system"),
    ("SDA de serveis TIC pel CTTI", "dynamic_purchasing_system"),
    ("Acuerdo marco de suministro de ordenadores", "framework_agreement"),
    ("Servei de neteja", None),
])
def test_standing_opportunities(text, kind):
    assert pscp.standing_kind(text) == kind


def test_publication_id_comes_from_the_link_only():
    assert pscp.publication_id("https://contractaciopublica.cat/ca/detall-publicacio/x/300946888") == "300946888"
    assert pscp.publication_id("https://contractaciopublica.cat/ca/detall-publicacio/x/abc") is None
    assert pscp.fetch_detail("../etc") is None
