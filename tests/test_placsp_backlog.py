"""PLACSP after an outage: more new pages than one run reads must not be lost."""

import re
from pathlib import Path

import pytest

from tender_watch import placsp

DEMO = (Path(placsp.__file__).parent / "demo" / "placsp.atom").read_text(encoding="utf-8")
HEAD = DEMO[: DEMO.index("<entry")]
TEMPLATE = DEMO[DEMO.index("<entry"): DEMO.index("</entry>") + len("</entry>")]
BASE = "https://contrataciondelestado.es/sindicacion/sindicacion_643/"
OLD_CURSOR = "2026-11-30T08:00:00+01:00"


def entry(number: int, updated: str) -> str:
    e = re.sub(r"licitacionesPerfilContratante/\d+", f"licitacionesPerfilContratante/{number}", TEMPLATE)
    return re.sub(r"<updated>[^<]*</updated>", f"<updated>{updated}</updated>", e, count=1)


def page(entries: list[str], next_url: str | None) -> bytes:
    head = re.sub(r'<link href="[^"]*" rel="next" />', f'<link href="{next_url}" rel="next" />' if next_url else "", HEAD)
    return (head + "".join(entries) + "</feed>").encode("utf-8")


@pytest.fixture
def feed(monkeypatch):
    """Five pages of changes made after the old cursor; the last one also holds
    older changes. Tender 1 changes twice: page 0 (newest) and page 3 (older)."""
    pages = {}
    urls = [placsp.FEED_URL] + [f"{BASE}p{i}.atom" for i in range(1, 6)]
    stamp = lambda day, hour: f"2026-12-{day:02d}T{hour:02d}:00:00+01:00"
    content = [
        [entry(1, stamp(9, 9)), entry(2, stamp(9, 8))],
        [entry(3, stamp(8, 9)), entry(4, stamp(8, 8))],
        [entry(5, stamp(6, 9)), entry(6, stamp(6, 8))],
        [entry(1, stamp(4, 9)), entry(7, stamp(4, 8))],
        [entry(8, stamp(2, 9)), entry(9, "2026-11-29T10:00:00+01:00")],
    ]
    for i, entries in enumerate(content):
        pages[urls[i]] = page(entries, urls[i + 1])
    monkeypatch.setattr(placsp, "_fixture_pages", lambda feed="placsp": None)
    requested = []

    def get(url):
        requested.append(url)
        return pages[url]

    monkeypatch.setattr(placsp.http, "get", get)
    return pages, requested


def ids(result):
    return [e["id"].removeprefix("PLACSP-") for e in result["entries"]]


def test_nothing_is_lost_when_there_are_more_pages_than_one_run_reads(feed):
    pages, requested = feed
    first = placsp.fetch(OLD_CURSOR, 2)
    assert ids(first) == ["1", "2", "3", "4"]
    assert first["truncated"] and first["newest"] == "2026-12-09T09:00:00+01:00"
    assert first["backlog"] == [{"url": f"{BASE}p2.atom", "until": OLD_CURSOR}]

    # Next run: nothing new at the head, so the pages left go to the backlog.
    second = placsp.fetch(first["newest"], 2, first["backlog"], first["read_after_gap"])
    assert ids(second) == ["5", "6"]  # head page: nothing new; then p2
    assert second["backlog"] == [{"url": f"{BASE}p3.atom", "until": OLD_CURSOR}]

    third = placsp.fetch(first["newest"], 3, second["backlog"], second["read_after_gap"])
    # Tender 1's older version is skipped: its newer one was read in the first run.
    assert ids(third) == ["7", "8"]
    assert third["backlog"] == [] and not third["truncated"] and third["read_after_gap"] == {}
    assert "2026-11-29" not in str(third["entries"])  # older than the old cursor


def test_a_normal_run_has_no_backlog(feed):
    result = placsp.fetch("2026-12-08T08:30:00+01:00", 20)
    assert ids(result) == ["1", "2", "3"]
    assert result["backlog"] == [] and not result["truncated"]


def test_a_first_run_reads_one_page_and_leaves_no_backlog(feed):
    result = placsp.fetch(None, 20)
    assert ids(result) == ["1", "2"] and result["backlog"] == []


def test_the_backlog_is_kept_between_runs_and_reported(feed, monkeypatch):
    from tender_watch import server, state
    from tender_watch.config import load_settings

    settings = {**load_settings(), "sources": {"placsp": {"enabled": True, "max_pages": 2}, "ted": {"enabled": False}}}
    monkeypatch.setattr(server, "load_settings", lambda: settings)
    state.save("example", {"schema": 1, "cursors": {"placsp": OLD_CURSOR, "ted": None}, "seen": {}})
    result = server.find_new_tenders()
    placsp_status = next(s for s in result["sources"] if s["source"] == "PLACSP")
    assert placsp_status["catching_up"] is True
    server.save_report("# Informe", "resumen")
    saved = state.load("example")["cursors"]
    assert saved["placsp_backlog"] == [{"url": f"{BASE}p2.atom", "until": OLD_CURSOR}]
    assert "PLACSP-1" in saved["placsp_read_after_gap"]
