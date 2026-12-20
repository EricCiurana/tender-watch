"""Countries: TED uses ISO 3166 alpha-3 codes for buyers and places, NUTS codes
for regions. A profile may say "EU" for the 27 member states."""

from __future__ import annotations

# ISO 3166 alpha-3 -> NUTS level 0. Greece is "EL" in NUTS.
EU_COUNTRIES = {
    "AUT": "AT", "BEL": "BE", "BGR": "BG", "HRV": "HR", "CYP": "CY", "CZE": "CZ",
    "DNK": "DK", "EST": "EE", "FIN": "FI", "FRA": "FR", "DEU": "DE", "GRC": "EL",
    "HUN": "HU", "IRL": "IE", "ITA": "IT", "LVA": "LV", "LTU": "LT", "LUX": "LU",
    "MLT": "MT", "NLD": "NL", "POL": "PL", "PRT": "PT", "ROU": "RO", "SVK": "SK",
    "SVN": "SI", "ESP": "ES", "SWE": "SE",
}


def countries(profile_filters: dict) -> list[str]:
    """The buyer countries to search in TED, as ISO alpha-3 codes. Default: Spain."""
    out: list[str] = []
    for c in profile_filters.get("countries") or ["ESP"]:
        out.extend(EU_COUNTRIES if c == "EU" else [c])
    return sorted(set(out))


def nuts_prefixes(profile_filters: dict) -> list[str]:
    """The NUTS prefixes where the work may be done ("EU" = any member state)."""
    out: list[str] = []
    for r in profile_filters["regions_nuts"]:
        out.extend(EU_COUNTRIES.values() if r == "EU" else [str(r)])
    return out


def to_nuts(place: str) -> str | None:
    """A TED place of performance as a NUTS code: country codes become NUTS level 0."""
    if place in EU_COUNTRIES:
        return EU_COUNTRIES[place]
    if place.startswith("anyw") or (len(place) == 3 and place.isalpha()):
        return None  # "anywhere", or a country outside the EU
    return place


def most_specific(codes: list[str]) -> list[str]:
    """Drops a code when a more specific one is there: ES with ES300 -> ES300."""
    return [c for c in codes if not any(o != c and o.startswith(c) for o in codes)]
