"""The same tender in PLACSP and TED.

Spanish tenders above the EU thresholds are published in both. PLACSP carries
more detail (solvency, awarding criteria, documents), so it wins. There is no
shared identifier in the data we read, so a TED notice is a duplicate when it
has the same deadline, a buyer with a very similar name, and a similar title.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any

BUYER_SIMILARITY = 0.85
TITLE_SIMILARITY = 0.55


def normalise(text: str | None) -> str:
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _similar(a: str | None, b: str | None) -> float:
    return SequenceMatcher(None, normalise(a), normalise(b)).ratio()


def find_duplicate(ted: dict[str, Any], others: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not ted.get("deadline"):
        return None
    for other in others:
        if other["source"] != "PLACSP" or not other.get("deadline"):
            continue
        if other["deadline"][:10] != ted["deadline"][:10]:
            continue
        if _similar(ted.get("buyer"), other.get("buyer")) < BUYER_SIMILARITY:
            continue
        if _similar(ted.get("title"), other.get("title")) >= TITLE_SIMILARITY or set(ted["cpvs"]) & set(other["cpvs"]):
            return other
    return None
