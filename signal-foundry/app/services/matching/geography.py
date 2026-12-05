"""Conservative, offline UK location evidence. Unknown areas stay unknown.

Postcode areas cross administrative boundaries: this deliberately maps only unambiguous
areas/outward codes. No buyer headquarters are used as a delivery location.
"""

import re
from dataclasses import dataclass, field

POSTCODE = re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})\b", re.I)
PLACES = {
    "ealing": ("Ealing", "Greater London", "London", "England"),
    "acton": ("Acton", "Greater London", "London", "England"),
    "greater london": ("", "Greater London", "London", "England"),
    "london": ("London", "Greater London", "London", "England"),
    "cardiff": ("Cardiff", "Cardiff", "South Wales", "Wales"),
    "newport": ("Newport", "Newport", "South Wales", "Wales"),
    "swansea": ("Swansea", "Swansea", "South Wales", "Wales"),
    "south wales": ("", "", "South Wales", "Wales"),
    "wales": ("", "", "Wales", "Wales"),
    "greater manchester": ("", "Greater Manchester", "North West", "England"),
    "manchester": ("Manchester", "Greater Manchester", "North West", "England"),
    "liverpool": ("Liverpool", "Merseyside", "North West", "England"),
    "north west": ("", "", "North West", "England"),
    "south west": ("", "", "South West", "England"),
    "north east": ("", "", "North East", "England"),
    "south east": ("", "", "South East", "England"),
    "east midlands": ("", "", "East Midlands", "England"),
    "west midlands": ("", "", "West Midlands", "England"),
    "east of england": ("", "", "East of England", "England"),
    "yorkshire and the humber": ("", "", "Yorkshire and the Humber", "England"),
    "scotland": ("", "", "Scotland", "Scotland"),
    "northern ireland": ("", "", "Northern Ireland", "Northern Ireland"),
}
NUTS = {
    "C": "North East",
    "D": "North West",
    "E": "Yorkshire and the Humber",
    "F": "East Midlands",
    "G": "West Midlands",
    "H": "East of England",
    "I": "London",
    "J": "South East",
    "K": "South West",
    "L": "Wales",
    "M": "Scotland",
    "N": "Northern Ireland",
}
UK_WIDE = {"uk", "uk-wide", "united kingdom", "nationwide", "uk wide"}


@dataclass
class Location:
    postcode: str | None = None
    postcode_area: str | None = None
    town_city: str | None = None
    county: str | None = None
    region: str | None = None
    location_regions: list[str] = field(default_factory=list)
    location_postcode_areas: list[str] = field(default_factory=list)
    location_confidence: str = "LOW"
    location_text: str = "Location not confirmed"
    raw_location_text: str = ""


def contains(text: str, phrase: str) -> bool:
    return bool(
        phrase.strip() and re.search(r"(?<!\w)" + re.escape(phrase.strip()) + r"(?!\w)", text, re.I)
    )


def places_in_text(text):
    found = []
    for name, place in PLACES.items():
        if not contains(text, name):
            continue
        if name == "acton" and not any(contains(text, clue) for clue in ("London", "Ealing")):
            continue
        if name == "newport" and not any(
            contains(text, clue) for clue in ("Wales", "Cardiff", "Swansea")
        ):
            continue
        if (
            name == "london"
            and re.search(r"\bLondon\s+(Road|Street|Avenue|Way)\b", text, re.I)
            and len(re.findall(r"\bLondon\b", text, re.I)) == 1
        ):
            continue
        found.append(place)
    return found


def postcode_place(outward: str):
    area = re.match(r"[A-Z]+", outward)[0]
    if area in {"W", "WC", "EC", "E", "N", "NW", "SE", "SW"}:
        return ("Acton" if outward == "W3" else "London", "Greater London", "London", "England")
    if area == "M":
        return (
            "Manchester" if outward in {"M1", "M2", "M3", "M4"} else "",
            "Greater Manchester",
            "North West",
            "England",
        )
    if outward in {"CF10", "CF11"}:
        return PLACES["cardiff"]
    if area == "CF":
        return ("", "", "South Wales", "Wales")
    if outward in {"NP19", "NP20"}:
        return PLACES["newport"]
    if outward in {"SA1", "SA2", "SA3"}:
        return PLACES["swansea"]
    if area == "SA":
        return ("", "", "Wales", "Wales")
    if outward in {"L1", "L2", "L3"}:
        return PLACES["liverpool"]
    if area == "L":
        return ("", "", "North West", "England")
    return None


def normalise_location(raw: str, description: str = "", nuts_codes: list | None = None) -> Location:
    result = Location(raw_location_text=raw)
    # Prefer delivery postcodes, never a postcode scraped from contact details in prose.
    postcodes = list(dict.fromkeys(f"{a.upper()} {b.upper()}" for a, b in POSTCODE.findall(raw)))
    places = []
    if postcodes:
        result.postcode = postcodes[0] if len(postcodes) == 1 else None
        result.location_postcode_areas = sorted({re.match(r"[A-Z]+", p)[0] for p in postcodes})
        result.postcode_area = (
            result.location_postcode_areas[0] if len(result.location_postcode_areas) == 1 else None
        )
        places = [p for code in postcodes if (p := postcode_place(code.split()[0]))]
        result.location_confidence = (
            "HIGH"  # Precise postcode is useful even if its region is unmapped.
        )
    if not postcodes:
        places = places_in_text(raw)
        if not places:
            delivery_sentences = re.split(r"[.\n]", description)
            relevant = " ".join(
                s
                for s in delivery_sentences
                if re.search(
                    r"\b(schools?|sites?|delivery|services?|cleaning|area|located|locations?|properties|contract|buildings?)\b",
                    s,
                    re.I,
                )
            )
            places = places_in_text(relevant)
        if places:
            result.location_confidence = "MEDIUM"
        else:
            regions = {
                NUTS[n[2]]
                for n in nuts_codes or []
                if len(n) >= 3 and n[:2] in {"UK", "TL"} and n[2] in NUTS
            }
            places = [PLACES[r.lower()] for r in regions if r.lower() in PLACES]
            if places:
                result.location_confidence = "MEDIUM"
    if places:
        result.location_regions = sorted({x for p in places for x in p if x})
        for index, name in enumerate(("town_city", "county", "region")):
            values = list(dict.fromkeys(p[index] for p in places if p[index]))
            setattr(result, name, " / ".join(values) if values else None)
        result.location_text = ", ".join(
            dict.fromkeys(
                x for x in [result.town_city, result.county, result.region, result.postcode] if x
            )
        )
    elif postcodes:
        result.location_text = ", ".join(postcodes)
    return result


def location_for(tender) -> Location:
    if hasattr(tender, "location_confidence"):
        return Location(**{name: getattr(tender, name) for name in Location.__dataclass_fields__})
    return normalise_location(tender.location_text, tender.description, tender.nuts_codes)


def geographic_fit(tender, profile) -> tuple[bool, bool, str]:
    """confirmed match, definite mismatch, reason. Broad UK procurement tags earn no points."""
    loc = location_for(tender)
    regions = getattr(profile, "regions", None) or []
    areas = {a.upper().strip() for a in (getattr(profile, "coverage_postcode_areas", None) or [])}
    known = loc.location_confidence != "LOW"
    if not known:
        return False, False, "Delivery location unknown; no geographic points"
    if any(r.lower().strip() in UK_WIDE for r in regions) and (
        loc.location_regions or loc.location_postcode_areas
    ):
        return True, False, "Confirmed UK delivery location within UK-wide coverage"
    labels = {r.casefold() for r in loc.location_regions}
    hit = any(r.strip().casefold() in labels for r in regions) or bool(
        areas.intersection(loc.location_postcode_areas)
    )
    # A multi-site contract needs coverage of all stated locations, not just one of them.
    all_postcodes_covered = bool(loc.location_postcode_areas) and set(
        loc.location_postcode_areas
    ).issubset(areas)
    scope_names = (loc.town_city or loc.county or loc.region or "").split(" / ")
    scopes = [
        set(x.casefold() for x in PLACES.get(name.casefold(), (name,)) if x)
        for name in scope_names
        if name
    ]
    requested = {r.strip().casefold() for r in regions}
    if hit and not all_postcodes_covered and scopes:
        hit = all(bool(scope.intersection(requested)) for scope in scopes)
    # Do not let broad NUTS metadata override a more precise delivery postcode/town.
    if not hit and not (regions or areas) and getattr(profile, "nuts_codes", None):
        requested_regions = {NUTS[n[2]] for n in profile.nuts_codes if len(n) >= 3 and n[2] in NUTS}
        hit = any(r.casefold() in labels for r in requested_regions)
    if hit:
        return True, False, f"Delivery location fits your coverage: {loc.location_text}"
    constrained = bool(regions or areas or getattr(profile, "nuts_codes", None))
    return (
        False,
        constrained,
        "Delivery location is outside your confirmed coverage"
        if constrained
        else "Coverage not specified; no geographic points",
    )
