from datetime import date

import pytest
import yaml

from tender_watch import config


def write_profile(tmp_path, monkeypatch, **changes):
    monkeypatch.delenv("TW_DEMO", raising=False)
    base = yaml.safe_load((config.DEMO_DIR / "example.yaml").read_text(encoding="utf-8"))
    for dotted, value in changes.items():
        section, key = dotted.split("__")
        base[section][key] = value
    folder = config.home_dir() / "profiles"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "acme.yaml").write_text(yaml.safe_dump(base, allow_unicode=True), encoding="utf-8")
    return config.load_profile("acme")


def test_a_profile_for_a_new_company_in_the_eu(tmp_path, monkeypatch):
    p = write_profile(tmp_path, monkeypatch,
                      company__founded=date(2027, 1, 15),
                      company__red_lines=["Nunca licencia perpetua."],
                      filters__countries=["EU"], filters__regions_nuts=["EU"],
                      filters__keywords={"cpv": ["73"], "words": ["asic", "circuito* integrado*"]})
    assert p["company"]["founded"] == date(2027, 1, 15)


@pytest.mark.parametrize("changes", [
    {"filters__countries": ["GBR"]},
    {"filters__countries": "EU"},
    {"filters__regions_nuts": ["europe"]},
    {"filters__keywords": {"cpv": ["73"]}},
    {"filters__keywords": {"cpv": ["7x"], "words": ["asic"]}},
    {"filters__keywords": {"cpv": ["73"], "words": ['"asic"']}},
    {"company__red_lines": "Nunca licencia perpetua."},
    {"company__founded": "enero"},
])
def test_profile_mistakes_are_explained(tmp_path, monkeypatch, changes):
    with pytest.raises(config.ConfigError):
        write_profile(tmp_path, monkeypatch, **changes)


def test_daily_profiles_and_one_run_for_another_profile(tmp_path, monkeypatch):
    monkeypatch.delenv("TW_DEMO", raising=False)
    home = config.home_dir()
    home.mkdir(parents=True, exist_ok=True)
    (home / "settings.yaml").write_text("settings_version: 1\nprofile: acme\ndaily_profiles: [acme, consultant]\n",
                                        encoding="utf-8")
    settings = config.load_settings()
    assert settings["profile"] == "acme" and settings["daily_profiles"] == ["acme", "consultant"]
    monkeypatch.setenv("TW_PROFILE", "consultant")
    assert config.load_settings()["profile"] == "consultant"
    monkeypatch.setenv("TW_PROFILE", "../secrets")
    with pytest.raises(config.ConfigError):
        config.load_settings()


def test_daily_profiles_default_to_the_profile(tmp_path, monkeypatch):
    monkeypatch.delenv("TW_DEMO", raising=False)
    home = config.home_dir()
    home.mkdir(parents=True, exist_ok=True)
    (home / "settings.yaml").write_text("settings_version: 1\nprofile: acme\n", encoding="utf-8")
    assert config.load_settings()["daily_profiles"] == ["acme"]


def test_a_natural_person(tmp_path, monkeypatch):
    p = write_profile(tmp_path, monkeypatch, company__legal_form="natural_person")
    assert p["company"]["legal_form"] == "natural_person"
    with pytest.raises(config.ConfigError):
        write_profile(tmp_path, monkeypatch, company__legal_form="freelancer")
