from datetime import date

import pytest

from tender_watch import config, dedup, filters

TODAY = date(2026, 12, 1)


def profile():
    return config.load_profile("example")


def tender(**overrides):
    base = {
        "id": "T", "source": "PLACSP", "status": "open", "deadline": "2026-12-20",
        "cpvs": ["72212000"], "nuts": ["ES300"], "budget_eur": 200000, "lots": [],
        "procedure": "open", "buyer": "Ayuntamiento X", "title": "Portal web",
    }
    return {**base, **overrides}


def test_a_good_tender_passes():
    assert filters.check(tender(), profile(), TODAY) == (None, [])


@pytest.mark.parametrize("overrides,reason", [
    ({"status": "awarded"}, "not_open"),
    ({"deadline": "2026-12-05"}, "deadline_too_close"),
    ({"cpvs": ["45000000"]}, "cpv"),
    ({"cpvs": ["30213000"]}, "cpv"),
    ({"nuts": ["FR101"]}, "region"),
    ({"budget_eur": 5000}, "budget"),
    ({"budget_eur": 9000000}, "budget"),
    ({"procedure": "negotiated_without_publicity"}, "procedure"),
])
def test_each_filter(overrides, reason):
    assert filters.check(tender(**overrides), profile(), TODAY)[0] == reason


def test_excluded_cpvs_do_not_count_but_others_still_can():
    assert filters.check(tender(cpvs=["48000000", "72212000"]), profile(), TODAY)[0] is None
    assert filters.relevant_cpvs(["48000000", "72212000"], ["72"], ["48"]) == ["72212000"]


def test_a_lot_within_budget_is_enough():
    t = tender(budget_eur=5_000_000, lots=[{"budget_eur": 400_000}])
    assert filters.check(t, profile(), TODAY)[0] is None


def test_missing_facts_pass_with_a_warning():
    reason, warnings = filters.check(tender(budget_eur=None, procedure="unknown:14", nuts=[]), profile(), TODAY)
    assert reason is None
    assert set(warnings) == {"budget_unknown", "procedure_unknown", "place_unknown"}


def test_ted_copy_of_a_placsp_tender_is_detected():
    p = tender(id="PLACSP-1", buyer="Alcaldía del Ayuntamiento de Don Benito", title="Digitalización con IA de servicios municipales")
    t = tender(id="TED-1", source="TED", buyer="Alcaldia del Ayuntamiento de Don Benito",
               title="Digitalización a través de IA de los servicios municipales", cpvs=["72220000"])
    assert dedup.find_duplicate(t, [p]) == (p, "likely")
    assert dedup.find_duplicate({**t, "deadline": "2026-12-21"}, [p]) is None
    assert dedup.find_duplicate({**t, "buyer": "Diputación de Badajoz"}, [p]) is None


def test_ted_copy_with_the_placsp_link_is_exact():
    url = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=AbC%2Fd%3D%3D"
    p = tender(id="PLACSP-1", buyer="Otro nombre", title="Otro título", deadline="2026-12-30", url=url)
    t = tender(id="TED-1", source="TED", placsp_link_id="AbC/d==")
    assert dedup.find_duplicate(t, [p]) == (p, "exact")
    assert dedup.find_duplicate({**t, "placsp_link_id": "otro"}, [p]) is None


def test_estimated_value_only_discards_below_the_minimum():
    # Example profile: 30,000 to 1,500,000 €.
    below = tender(budget_eur=None, estimated_value_eur=20_000)
    assert filters.check(below, profile(), TODAY)[0] == "budget"
    inside = tender(budget_eur=None, estimated_value_eur=600_000)
    assert filters.check(inside, profile(), TODAY) == (None, ["budget_is_estimated_value"])
    # The budget may still be within range: it passes, flagged.
    above = tender(budget_eur=None, estimated_value_eur=11_892_870)
    reason, warnings = filters.check(above, profile(), TODAY)
    assert reason is None and "estimated_value_over_max" in warnings
    lot_inside = tender(budget_eur=None, estimated_value_eur=3_000_000,
                        lots=[{"estimated_value_eur": 2_000_000}, {"estimated_value_eur": 1_000_000}])
    assert "estimated_value_over_max" not in filters.check(lot_inside, profile(), TODAY)[1]


def test_invalid_profiles_are_rejected(isolated, monkeypatch):
    monkeypatch.delenv("TW_DEMO")
    folder = isolated / "profiles"
    folder.mkdir(parents=True)
    (folder / "bad.yaml").write_text("profile_version: 1\ncompany: {name: X, description: Y}\nfilters: {cpv_include: ['72a'], regions_nuts: [ES]}\n", encoding="utf-8")
    with pytest.raises(config.ConfigError, match="cpv_include"):
        config.load_profile("bad")


def test_keywords_for_broad_cpv_codes():
    p = profile()
    p["filters"]["cpv_include"] = ["31712", "48", "73"]
    p["filters"]["cpv_exclude"] = []
    p["filters"]["keywords"] = {"cpv": ["48", "73"], "words": ["asic", "circuito* integrado*", "microelectr*", "eda"]}
    p["filters"]["budget_eur"] = {}
    rd = dict(cpvs=["73100000"], budget_eur=None, estimated_value_eur=None)
    assert filters.check(tender(title="Diseño de un ASIC analógico", **rd), p, TODAY)[0] is None
    assert filters.check(tender(title="Estudio de microelectrónica de potencia", **rd), p, TODAY)[0] is None
    assert filters.check(tender(title="Investigación sobre la edad de los olivos", **rd), p, TODAY)[0] == "keywords"
    assert filters.check(tender(title="Licencias de AutoCAD", cpvs=["48321000"], budget_eur=None), p, TODAY)[0] == "keywords"
    # A narrow code needs no word.
    assert filters.check(tender(title="Suministro de chips", cpvs=["31712110"], budget_eur=None), p, TODAY)[0] is None
    # TED's own full-text match is not enough: the word must be in the titles,
    # descriptions or lots, in any of their languages.
    assert filters.check(tender(title="Obras", search_text="Stavebné práce", **rd), p, TODAY)[0] == "keywords"
    assert filters.check(tender(title="Lot 3", search_text="Conception d'un ASIC", **rd), p, TODAY)[0] is None
    # Words in a lot's title count too.
    assert filters.check(tender(title="Servicios de I+D", lots=[{"title": "Lote 2: circuitos integrados"}], **rd), p, TODAY)[0] is None


def test_eu_regions():
    p = profile()
    p["filters"]["regions_nuts"] = ["EU"]
    assert filters.check(tender(nuts=["FR101"]), p, TODAY)[0] is None
    assert filters.check(tender(nuts=["EL30"]), p, TODAY)[0] is None
    assert filters.check(tender(nuts=["UKI3"]), p, TODAY)[0] == "region"
