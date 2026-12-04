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
    q = ted.build_query(["722", "7215", "x"], date(2026, 12, 1))
    assert q.startswith("buyer-country=ESP AND publication-date>=20261201 AND (")
    assert "classification-cpv=72200000" in q and "classification-cpv=72150000" in q
    assert "x" not in q.split("AND (")[1]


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
    assert t["budget_eur"] == 300.3
    assert t["cpvs"] == ["72200000"]
    assert t["nuts"] == ["ES300"]
    assert t["status"] == "open"
    assert ted.parse_notice({**n, "deadline-receipt-tender-date-lot": None})["status"] == "not_a_call_for_tenders"


@pytest.mark.parametrize("url", ["https://evil.example/x", "http://contrataciondelestado.es/x", "https://contrataciondelestado.es.evil.example/"])
def test_only_official_hosts(url):
    with pytest.raises(http.SourceError):
        http.check_host(url)
