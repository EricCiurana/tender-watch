"""Checks the settings and the profiles. Used by install.ps1 and the daily task.

    python -m tender_watch.check                   # the default profile and the daily ones
    python -m tender_watch.check --daily-profiles  # prints the daily profiles' names
"""

from __future__ import annotations

import sys

from .config import ConfigError, load_profile, load_settings, profile_path


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        settings = load_settings()
        if "--daily-profiles" in argv:
            print(" ".join(settings["daily_profiles"]))
            return 0
        names = list(dict.fromkeys([settings["profile"], *settings["daily_profiles"]]))
        for name in names:
            load_profile(name)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1
    for name in names:
        role = " (default)" if name == settings["profile"] else ""
        daily = ", daily" if name in settings["daily_profiles"] else ""
        print(f"OK: profile '{name}'{role}{daily} ({profile_path(name)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
