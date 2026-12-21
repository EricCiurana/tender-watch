from datetime import date

import pytest

from tender_watch import http, placsp, ted


def entries():
    return {e["id"]: e for e in placsp.fetch(None, 5)["entries"]}


def test_placsp_reads_the_demo_feed():
    result = placsp.fetch(None, 5)
    assert result["feed_updated"] == "2026-11-30T20:15:26.312+01:00"
    assert len(result["entries"]) == 7


def test_placsp_real_entry_with_lots_solvency_and_documents():
    e = entries()["PLACSP-21026789"]
    assert e["status"] == "open"
    assert e["procedure"] == "open_simplified"
    assert e["deadline"] == "2026-12-15 09:00"
    assert e["budget_eur"] == 139302.52
    assert [lot["id"] for lot in e["lots"]] == ["1", "2", "3"]
    assert e["nuts"] == ["ES612"]
    assert {s["kind"] for s in e["solvency_criteria"]} == {"technical", "financial"}
    assert any(a["weight"] == 70 for a in e["awarding_criteria"])
    assert {d["kind"] for d in e["documents"]} == {"legal", "technical"}


def test_placsp_unknown_procedure_codes_are_kept_visible():
    assert any(e["procedure"] == "unknown:14" for e in entries().values())


def test_placsp_cursor_compares_instants_not_strings():
    # 01:30 at +02:00 is earlier than 00:45 at +00:00, although the string sorts after it.
    assert not placsp._after("2026-03-29T01:30:00+02:00", "2026-03-29T00:45:00+00:00")
    assert placsp._after("2026-12-01T10:00:00+01:00", "2026-12-01T09:59:00+01:00")


def test_ted_query_uses_cpv_hierarchy():
    q = ted.build_query({"cpv_include": ["722", "7215", "x"]}, date(2026, 12, 1))
    assert q.startswith("buyer-country=ESP AND publication-date>=20261201 AND (")
    assert q.endswith(" SORT BY publication-number DESC")
    assert "classification-cpv=72200000" in q and "classification-cpv=72150000" in q
    assert "x" not in q.split("AND (")[1]


def test_ted_query_for_the_eu_with_keywords_for_broad_codes():
    q = ted.build_query({
        "countries": ["EU"], "cpv_include": ["31712", "48", "73"],
        "keywords": {"cpv": ["48", "73"], "words": ["asic", "circuito* integrado*", "microelectr*", "mixed-signal"]},
    }, date(2026, 11, 9))
    assert q.startswith("buyer-country IN (AUT BEL BGR ") and len(q.split("IN (")[1].split(")")[0].split()) == 27
    # One full text condition per word: inside one FT~(...) TED requires all of them.
    assert ('(classification-cpv=31712000) OR ((classification-cpv=48000000 OR classification-cpv=73000000) AND '
            '(FT~(asic) OR FT~"circuito integrado" OR FT=(microelectr*) OR FT~"mixed-signal"))') in q


def test_ted_foreign_notice_uses_the_spanish_translation_and_nuts():
    n = {"publication-number": "5-2026", "title-proc": {"fra": "Conception de circuits analogiques"},
         "notice-title": {"spa": "Francia – Servicios de I+D – Diseño de circuitos analógicos", "fra": "x"},
         "place-of-performance": ["FRA", "FR101"], "deadline-receipt-tender-date-lot": ["2027-01-20+01:00"]}
    t = ted.parse_notice(n, spain_only=False)
    assert t["title"] == "Diseño de circuitos analógicos" and t["language"] == "fra"
    assert t["nuts"] == ["FR101"]
    assert ted.parse_notice({**n, "place-of-performance": ["DEU"]}, spain_only=False)["nuts"] == ["DE"]
    assert ted.parse_notice({**n, "place-of-performance": ["anyw"]}, spain_only=False)["nuts"] == []


def test_ted_notice_parsing():
    n = {
        "publication-number": "1-2026",
        "notice-title": {"spa": "España – Servicios TI – Portal de empleo"},
        "buyer-name": {"spa": ["Ayuntamiento X"]},
        "classification-cpv": ["72200000", "72200000"],
        "deadline-receipt-tender-date-lot": ["2026-12-11+01:00", "2026-12-09+01:00"],
        "place-of-performance": ["ES300", "ESP"],
        "estimated-value-lot": ["100.10", "200.20"],
        "links": {"html": {"SPA": "https://ted.europa.eu/es/notice/-/detail/1-2026"}},
    }
    t = ted.parse_notice(n)
    assert t["title"] == "Portal de empleo"
    assert t["deadline"] == "2026-12-09"  # the earliest lot deadline
    assert t["budget_eur"] is None  # TED gives the estimated value, not the budget
    assert t["estimated_value_eur"] == 300.3
    assert t["cpvs"] == ["72200000"]
    assert t["nuts"] == ["ES300"]
    assert t["status"] == "open"
    assert ted.parse_notice({**n, "deadline-receipt-tender-date-lot": None})["status"] == "not_a_call_for_tenders"


def full_notice(pub):
    import json
    from pathlib import Path
    data = json.loads((Path(__file__).parent / "fixtures" / "ted-full.json").read_text(encoding="utf-8"))
    return next(ted.parse_notice(n) for n in data["notices"] if n["publication-number"] == pub)


def test_ted_full_notice_single_lot():
    t = full_notice("756468-2026")
    assert t["title"].startswith("Digitalización a través de Inteligencia Artificial")
    assert t["description"].startswith("El Ayuntamiento tiene la necesidad")
    assert t["notice_type"] == "cn-standard" and t["status"] == "open"
    assert t["procedure"] == "open"
    assert t["deadline"] == "2026-12-09 14:00"
    assert t["estimated_value_eur"] == 289010.5 and t["budget_eur"] is None
    assert t["lots"] == []
    assert t["duration"] == ["140 days"]
    assert [(s["kind"], s["code"]) for s in t["solvency_criteria"]] == [
        ("financial", "slc-stand-to-gen"), ("technical", "slc-abil-ref-services"), ("technical", "slc-abil-qual-inst")]
    assert [a["weight"] for a in t["awarding_criteria"]] == [25, 30, 5, 30, 10]
    assert {a["type"] for a in t["awarding_criteria"]} == {"quality", "price"}
    assert t["placsp_link_id"] == "AygXW6WRn394zIRvjBVCSw=="
    assert {d["kind"] for d in t["documents"]} == {"tender_documents", "notice_pdf"}


def test_ted_full_notice_with_lots():
    t = full_notice("757070-2026")
    assert [(lot["id"], lot["estimated_value_eur"]) for lot in t["lots"]] == [("LOT-0001", 368925.07), ("LOT-0002", 240640.0)]
    assert t["lots"][0]["title"].startswith("Lote 1:")
    assert t["estimated_value_eur"] == 609565.07
    assert t["deadline"] == "2026-12-11 23:59"
    assert len(t["solvency_criteria"]) == 3  # repeated for each lot in TED
    assert len(t["awarding_criteria"]) == 6
    assert t["duration"] == ["1 year"]


def test_ted_full_notice_anywhere_and_no_value():
    t = full_notice("845330-2026")
    assert t["nuts"] == ["ES618"] and t["places"] == ["anywhere"]
    assert t["estimated_value_eur"] is None
    assert t["placsp_link_id"] is None  # its documents are on a regional platform
    assert t["awarding_criteria"] == [{"description": "Ver PCAP", "type": "quality", "weight": None, "weight_kind": None}]


def test_ted_unknown_procedure_and_award_notices():
    t = full_notice("756468-2026")
    assert t["procedure"] == "open"
    from tender_watch import ted as ted_module
    raw = {"publication-number": "2-2026", "procedure-type": "innovation", "notice-type": "can-standard",
           "deadline-receipt-tender-date-lot": ["2026-12-20+01:00"]}
    other = ted_module.parse_notice(raw)
    assert other["procedure"] == "unknown:innovation"
    assert other["status"] == "not_a_call_for_tenders"


def test_ted_value_in_another_currency_is_not_used():
    raw = {"publication-number": "3-2026", "estimated-value-proc": "1000", "estimated-value-cur-proc": "USD"}
    assert ted.parse_notice(raw)["estimated_value_eur"] is None


def test_placsp_link_id():
    from tender_watch import dedup
    url = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=RmE1CWd1tGEaF6cS8TCh%2FA%3D%3D"
    assert dedup.placsp_link_id(url) == "RmE1CWd1tGEaF6cS8TCh/A=="
    assert dedup.placsp_link_id(url.replace("contrataciondelestado.es", "evil.example")) is None
    assert dedup.placsp_link_id(None) is None
    assert entries()["PLACSP-21026789"]["placsp_link_id"]


@pytest.mark.parametrize("url", ["https://evil.example/x", "http://contrataciondelestado.es/x", "https://contrataciondelestado.es.evil.example/"])
def test_only_official_hosts(url):
    with pytest.raises(http.SourceError):
        http.check_host(url)


def test_aggregated_feed_has_its_own_ids():
    res = placsp.fetch(None, 20, feed="aggregated")
    t = res["entries"][0]
    assert t["id"] == "PLACSP-AGR-90000101" and t["source"] == "PLACSP" and t["feed"] == "aggregated"
    assert t["buyer_city"] == "Vilaexemple" and t["nuts"] == ["ES511"]
    assert placsp.FEEDS["aggregated"]["url"].startswith("https://contrataciondelsectorpublico.gob.es/")
    main = placsp.fetch(None, 20)["entries"]
    assert all(e["feed"] == "placsp" and not e["id"].startswith("PLACSP-AGR-") for e in main)


def test_both_placsp_domains_are_allowed():
    from tender_watch import http
    http.check_host(placsp.FEEDS["placsp"]["url"])
    http.check_host("https://contrataciondelestado.es/sindicacion/x.atom")
    with pytest.raises(http.SourceError):
        http.check_host("https://contrataciondelsectorpublico.gob.es.evil.example/x")
