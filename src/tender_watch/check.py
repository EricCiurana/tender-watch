"""Checks the settings and the active profile. Used by install.ps1.

    python -m tender_watch.check
"""

from __future__ import annotations

import sys

from .config import ConfigError, load_profile, load_settings, profile_path


def main() -> int:
    try:
        settings = load_settings()
        load_profile(settings["profile"])
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1
    print(f"OK: profile '{settings['profile']}' ({profile_path(settings['profile'])})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
