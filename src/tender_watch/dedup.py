"""The same tender in PLACSP and TED.

Spanish tenders above the EU thresholds are published in both. PLACSP carries
more detail (solvency thresholds, documents), so it wins.

1. Exact: TED's link to the tender documents is often PLACSP's own deeplink,
   with the same idEvl as the PLACSP entry.
2. Otherwise, likely: the same deadline date, a buyer with a very similar name,
   and a similar title or a shared CPV code.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

BUYER_SIMILARITY = 0.85
TITLE_SIMILARITY = 0.55
PLACSP_HOSTS = {"contrataciondelestado.es", "www.contrataciondelestado.es"}


def placsp_link_id(url: str | None) -> str | None:
    """The idEvl of a PLACSP deeplink: the same in PLACSP's feed and in TED's document link."""
    if not url:
        return None
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if parsed.hostname not in PLACSP_HOSTS:
        return None
    values = parse_qs(parsed.query).get("idEvl")
    return unquote(values[0]) if values and values[0] else None


def normalise(text: str | None) -> str:
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _similar(a: str | None, b: str | None) -> float:
    return SequenceMatcher(None, normalise(a), normalise(b)).ratio()


def find_duplicate(ted: dict[str, Any], others: list[dict[str, Any]]) -> tuple[dict[str, Any], str] | None:
    """Returns (the PLACSP tender, "exact" or "likely"), or None."""
    placsp = [o for o in others if o.get("source") == "PLACSP"]
    if key := ted.get("placsp_link_id"):
        for other in placsp:
            if (other.get("placsp_link_id") or placsp_link_id(other.get("url"))) == key:
                return other, "exact"
    if not ted.get("deadline"):
        return None
    for other in placsp:
        if not other.get("deadline") or other["deadline"][:10] != ted["deadline"][:10]:
            continue
        if _similar(ted.get("buyer"), other.get("buyer")) < BUYER_SIMILARITY:
            continue
        if _similar(ted.get("title"), other.get("title")) >= TITLE_SIMILARITY or set(ted["cpvs"]) & set(other["cpvs"]):
            return other, "likely"
    return None
