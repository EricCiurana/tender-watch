"""Starts the demo from scratch. Used by the launchers with -Demo.

    python -m tender_watch.demo_reset

The demo is a fixed snapshot: once its tenders are reported, a second demo run
would find nothing new. This forgets what the demo reported and deletes the demo
tracking list. Real runs, and the demo reports already written, are untouched.
"""

from __future__ import annotations

import sys
from pathlib import Path

from .config import home_dir


def demo_files(home: Path) -> list[Path]:
    return sorted([*(home / "state").glob("demo-*.json"), *(home / "tracking").glob("demo-*.xlsx")])


def main() -> int:
    kept = []
    for path in demo_files(home_dir()):
        try:
            path.unlink()
        except PermissionError:
            kept.append(path)
    for path in kept:
        # Printed, not raised: the demo still runs, it just finds less.
        print(f"Could not delete {path} (open in Excel?). Close it to start the demo from scratch.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
