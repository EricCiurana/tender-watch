from datetime import date

from tender_watch import pscp


def test_query_asks_only_for_open_tenders_in_the_profile_codes():
    where = pscp.build_where(["722", "73", "x"], date(2026, 12, 1), date(2026, 12, 21))
    assert where.startswith("fase_publicacio = 'Anunci de licitació'")
    assert "data_publicacio_anunci >= '2026-12-01T00:00:00'" in where
    assert "termini_presentacio_ofertes >= '2026-12-21T00:00:00'" in where
    assert "(starts_with(codi_cpv, '722') OR starts_with(codi_cpv, '73'))" in where
    assert "'x'" not in where


def test_rows_of_one_tender_become_one_tender_with_lots():
    entries = {t["id"]: t for t in pscp.fetch(["72"], date(2026, 11, 1), date(2026, 12, 1))["entries"]}
    t = entries["PSCP-ficticia-0000-0000-0000-000000000102"]
    assert [lot["id"] for lot in t["lots"]] == ["1", "2"]
    assert [lot["budget_eur"] for lot in t["lots"]] == [40000.0, 55000.0]
    assert t["cpvs"] == ["72220000", "72212224"] and t["budget_eur"] == 95000.0
    assert t["description"] is None  # each lot has its own
    assert t["procedure"] == "open_simplified" and t["status"] == "open" and t["language"] == "cat"
    single = entries["PSCP-ficticia-0000-0000-0000-000000000101"]
    assert single["lots"] == [] and single["deadline"] == "2026-12-21 09:00"
    assert single["url"].startswith("https://contractaciopublica.cat/") and single["nuts"] == ["ES511"]


def test_phases_and_procedures():
    row = {"id_intern": "a", "fase_publicacio": "Expedient en avaluació", "procediment": "Associació per a la innovació",
           "codi_cpv": "73100000-3", "tipus_contracte": "Obres"}
    t = pscp.group([row])[0]
    assert t["status"] == "evaluation" and t["procedure"] == "unknown:Associació per a la innovació"
    assert t["contract_type"] == "works" and t["cpvs"] == ["73100000"] and t["nuts"] == ["ES51"]


def test_categories_with_their_own_ids_are_one_tender():
    link = {"url": "https://contractaciopublica.cat/ca/detall-publicacio/abc/300586071"}
    rows = [
        {"id_intern": "a1", "enllac_publicacio": link, "denominacio": "Sistema Dinàmic d'Adquisició de serveis",
         "objecte_contracte": "Categoria 1: innovació", "fase_publicacio": "Anunci de licitació", "codi_cpv": "72220000-3"},
        {"id_intern": "b2", "enllac_publicacio": link, "denominacio": "Sistema Dinàmic d'Adquisició de serveis",
         "objecte_contracte": "Categoria 2: transformació digital", "fase_publicacio": "Anunci de licitació",
         "codi_cpv": "79411000-8"},
    ]
    [t] = pscp.group(rows)
    assert t["id"] == "PSCP-a1" and len(t["lots"]) == 2 and t["publication_id"] == "300586071"
    assert t["standing"] == "dynamic_purchasing_system" and t["cpvs"] == ["72220000", "79411000"]
