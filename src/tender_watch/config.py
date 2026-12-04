"""Settings, profiles and on-disk locations.

Everything the agent keeps (settings, company profiles, state, tracking lists,
reports, logs) lives in one home folder outside the repository:

- Windows: %LOCALAPPDATA%\\tender-watch
- elsewhere: ~/.local/share/tender-watch
- override with TW_HOME

Real company profiles live there too, never in the repository.
TW_DEMO=1 switches to the packaged demo data and separate demo files.
"""

from __future__ import annotations

import os
import re
from datetime import date
from pathlib import Path
from typing import Any

import yaml

PACKAGE_DIR = Path(__file__).parent
DEMO_DIR = PACKAGE_DIR / "demo"
DEMO_TODAY = date(2026, 12, 1)  # the demo data is a snapshot; its "today" is fixed

PROCEDURES = {
    "open", "open_simplified", "restricted", "negotiated_with_publicity",
    "negotiated_without_publicity", "competitive_dialogue", "internal_rules",
}
LANGUAGES = {"es", "en"}


class ConfigError(ValueError):
    """Settings or a profile are invalid. The message says what to fix."""


def home_dir() -> Path:
    if override := os.environ.get("TW_HOME"):
        return Path(override)
    if local_appdata := os.environ.get("LOCALAPPDATA"):
        return Path(local_appdata) / "tender-watch"
    return Path.home() / ".local" / "share" / "tender-watch"


def demo_mode() -> bool:
    return os.environ.get("TW_DEMO") == "1"


def today() -> date:
    return DEMO_TODAY if demo_mode() else date.today()


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_settings() -> dict[str, Any]:
    settings = yaml.safe_load((PACKAGE_DIR / "defaults.yaml").read_text(encoding="utf-8"))
    user_file = home_dir() / "settings.yaml"
    if user_file.exists():
        user = yaml.safe_load(user_file.read_text(encoding="utf-8")) or {}
        if not isinstance(user, dict):
            raise ConfigError(f"{user_file} must contain a YAML mapping")
        settings = _merge(settings, user)
    if settings.get("settings_version") != 1:
        raise ConfigError("settings_version must be 1")
    if settings.get("report_language") not in LANGUAGES:
        raise ConfigError(f"report_language must be one of {sorted(LANGUAGES)}")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", str(settings.get("profile", ""))):
        raise ConfigError("profile must be a plain file name, such as example or acme.local")
    if demo_mode():
        settings["profile"] = "example"
    return settings


def profile_path(name: str) -> Path:
    if demo_mode():
        return DEMO_DIR / "example.yaml"
    return home_dir() / "profiles" / f"{name}.yaml"


def load_profile(name: str) -> dict[str, Any]:
    path = profile_path(name)
    if not path.exists():
        raise ConfigError(f"profile not found: {path}")
    profile = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    _validate_profile(profile, path)
    return profile


def _validate_profile(p: dict[str, Any], path: Path) -> None:
    def fail(msg: str) -> None:
        raise ConfigError(f"{path.name}: {msg}")

    if p.get("profile_version") != 1:
        fail("profile_version must be 1")
    company = p.get("company") or {}
    if not company.get("name") or not company.get("description"):
        fail("company.name and company.description are required")
    f = p.get("filters") or {}
    for key in ("cpv_include", "cpv_exclude"):
        codes = f.get(key, [])
        if not isinstance(codes, list) or not all(re.fullmatch(r"\d{1,8}", str(c)) for c in codes):
            fail(f"filters.{key} must be a list of CPV prefixes (digits only)")
    if not f.get("cpv_include"):
        fail("filters.cpv_include needs at least one CPV prefix")
    regions = f.get("regions_nuts", [])
    if not regions or not all(re.fullmatch(r"[A-Z]{2}[A-Z0-9]{0,3}", str(r)) for r in regions):
        fail("filters.regions_nuts must list NUTS codes such as ES, ES30 or ES300")
    budget = f.get("budget_eur") or {}
    lo, hi = budget.get("min", 0), budget.get("max")
    if not isinstance(lo, (int, float)) or (hi is not None and (not isinstance(hi, (int, float)) or hi < lo)):
        fail("filters.budget_eur needs numbers, with max >= min")
    if not isinstance(f.get("min_days_to_deadline", 0), int):
        fail("filters.min_days_to_deadline must be a whole number of days")
    unknown = set(f.get("procedures", [])) - PROCEDURES
    if unknown:
        fail(f"unknown procedures {sorted(unknown)}; use {sorted(PROCEDURES)}")
