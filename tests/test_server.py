import json
import os
import sys

import anyio
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from openpyxl import load_workbook

from tender_watch import server, tracker


def run_once(fit="high"):
    result = server.find_new_tenders()
    for c in result["candidates"]:
        assert server.record_assessment(c["id"], fit, "Motivo de prueba.")["ok"]
    return result, server.save_report("# Informe", "Resumen")


def test_demo_run_finds_the_fictional_and_real_candidates():
    result = server.find_new_tenders()
    ids = {c["id"] for c in result["candidates"]}
    assert {"PLACSP-90000001", "PLACSP-90000002", "TED-757070-2026"} <= ids
    assert result["discarded"]["not_open"] >= 2
    assert all(s["ok"] and not s.get("stale") for s in result["sources"])


def test_ted_copy_of_a_placsp_tender_is_dropped_by_its_link():
    result = server.find_new_tenders()
    ids = {c["id"] for c in result["candidates"]}
    assert "TED-999001-2026" not in ids
    assert {"dropped": "TED-999001-2026", "kept": "PLACSP-90000001", "match": "exact"} in result["duplicates"]


def test_nothing_is_reported_twice():
    run_once()
    again = server.find_new_tenders()
    assert again["candidates"] == []


def test_the_tracking_list_keeps_the_teams_columns(isolated):
    _, saved = run_once()
    path = saved["tracking_list"]["path"]
    wb = load_workbook(path)
    ws = wb.active
    status_col = tracker.KEYS.index("team_status") + 1
    notes_col = tracker.KEYS.index("notes") + 1
    ws.cell(row=2, column=status_col, value="Interesa")
    ws.cell(row=2, column=notes_col, value="Lo lleva Ana")
    tender_id = ws.cell(row=2, column=1).value
    wb.save(path)

    tracker.apply("example", "es", [], [{"id": tender_id, "status": "evaluation", "deadline": "2026-12-30", "budget_eur": 1}])
    ws = load_workbook(path).active
    assert ws.cell(row=2, column=status_col).value == "Interesa"
    assert ws.cell(row=2, column=notes_col).value == "Lo lleva Ana"
    assert ws.cell(row=2, column=tracker.KEYS.index("official_status") + 1).value == "En evaluación"


def test_fit_none_is_remembered_but_not_tracked():
    _, saved = run_once(fit="none")
    assert saved["tracking_list"]["added"] == 0
    assert server.find_new_tenders()["candidates"] == []


def test_unassessed_candidates_are_tracked_as_such():
    server.find_new_tenders()
    saved = server.save_report("# Informe", "")
    assert saved["not_assessed"] > 0
    rows = tracker.read_rows("example", "es")
    assert {r["fit"] for r in rows} == {"Sin evaluar"}


def test_a_locked_spreadsheet_waits_and_is_applied_later(monkeypatch):
    real_save = tracker.Workbook.save

    def locked(self, path):
        raise PermissionError("open in Excel")

    monkeypatch.setattr(tracker.Workbook, "save", locked)
    _, saved = run_once()
    assert saved["tracking_list"]["saved"] is False
    monkeypatch.setattr(tracker.Workbook, "save", real_save)
    result = tracker.apply("example", "es", [], [])
    assert result["saved"] and result["added"] > 0


def test_the_report_can_be_corrected_in_the_same_run():
    _, first = run_once()
    rows_before = len(tracker.read_rows("example", "es"))
    second = server.save_report("# Informe corregido", "Resumen corregido")
    assert second["corrected"] and second["saved_to"] == first["saved_to"]
    with open(first["saved_to"], encoding="utf-8") as f:
        assert f.read() == "# Informe corregido"
    assert len(tracker.read_rows("example", "es")) == rows_before


def test_assessments_are_validated():
    server.find_new_tenders()
    assert not server.record_assessment("PLACSP-90000001", "excellent", "x")["ok"]
    assert not server.record_assessment("PLACSP-90000001", "high", "   ")["ok"]
    assert not server.record_assessment("unknown", "high", "x")["ok"]


def test_last_run_for_notifications(isolated):
    run_once()
    last = json.loads((isolated / "last_run.json").read_text(encoding="utf-8"))
    assert last["summary"] == "Resumen" and last["demo"] is True


def test_mcp_tools_over_stdio():
    async def scenario():
        params = StdioServerParameters(command=sys.executable, args=["-m", "tender_watch.server"], env=dict(os.environ))
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return sorted(t.name for t in (await session.list_tools()).tools)

    assert anyio.run(scenario) == [
        "find_new_tenders", "get_profile", "get_tracking_list", "record_assessment", "save_report",
    ]


def test_demo_reset_starts_the_demo_from_scratch(isolated):
    from tender_watch import demo_reset
    run_once()
    assert server.find_new_tenders()["candidates"] == []
    (isolated / "state" / "example.json").write_text("{}", encoding="utf-8")  # a real run's state
    assert demo_reset.main() == 0
    assert (isolated / "state" / "example.json").exists()
    assert not list((isolated / "tracking").glob("demo-*"))
    assert server.find_new_tenders()["candidates"]


def test_the_aggregated_feed_has_its_own_cursor(isolated):
    from tender_watch import state
    result = server.find_new_tenders()
    labels = [s["source"] for s in result["sources"]]
    assert labels == ["PLACSP", "PLACSP (plataformas agregadas)", "TED", "PSCP (Catalunya)"]
    # The demo's aggregated tender is also in PSCP, which is its source.
    assert {"dropped": "PLACSP-AGR-90000101", "kept": "PSCP-ficticia-0000-0000-0000-000000000101",
            "match": "likely"} in result["duplicates"]
    server.save_report("# Informe", "resumen")
    cursors = state.load("example")["cursors"]
    assert cursors["aggregated"] == "2026-11-30T20:30:00.000+01:00" and cursors["placsp"]


def test_pscp_candidates_get_the_full_notice_and_a_solvency_check(isolated):
    result = server.find_new_tenders()
    t = next(c for c in result["candidates"] if c["id"] == "PSCP-ficticia-0000-0000-0000-000000000102")
    assert t["harmonised"] is False and t["final_guarantee_eur"] == 4750.0
    assert [(r["required_eur"], r["result"]) for r in t["solvency_check"]] == [(142500.0, "meets"), (66500.0, "meets")]
    pscp_status = next(s for s in result["sources"] if s["source"] == "PSCP (Catalunya)")
    assert pscp_status["sweep_of_all_open"] is True
