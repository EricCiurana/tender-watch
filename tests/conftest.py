from pathlib import Path

import pytest

DEMO = Path(__file__).parents[1] / "src" / "tender_watch" / "demo"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Every test: its own empty home, the packaged demo data, no network."""
    monkeypatch.setenv("TW_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("TW_DEMO", "1")
    monkeypatch.delenv("TW_FIXTURES_DIR", raising=False)
    from tender_watch import http, server

    def no_network(*args, **kwargs):
        raise AssertionError("tests must not use the network")

    monkeypatch.setattr(http, "_request", no_network)
    server._run.clear()
    return tmp_path / "home"
