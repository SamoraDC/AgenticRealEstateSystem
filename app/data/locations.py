"""Places known by the local catalog, and the time zone of each state."""

import re
import unicodedata

# Listing area: (municipality, county). Neighborhoods point to the city they belong to.
CATALOG_AREAS: dict[str, tuple[str, str]] = {
    "Brickell": ("Miami", "Miami-Dade"),
    "Coconut Grove": ("Miami", "Miami-Dade"),
    "Design District": ("Miami", "Miami-Dade"),
    "Downtown Miami": ("Miami", "Miami-Dade"),
    "Wynwood": ("Miami", "Miami-Dade"),
    "Miami Beach": ("Miami Beach", "Miami-Dade"),
    "South Beach": ("Miami Beach", "Miami-Dade"),
    "Aventura": ("Aventura", "Miami-Dade"),
    "Coral Gables": ("Coral Gables", "Miami-Dade"),
    "Key Biscayne": ("Key Biscayne", "Miami-Dade"),
    "Miami Shores": ("Miami Shores", "Miami-Dade"),
    "Pinecrest": ("Pinecrest", "Miami-Dade"),
    "Fort Lauderdale": ("Fort Lauderdale", "Broward"),
    "Hollywood": ("Hollywood", "Broward"),
}

NEIGHBORHOODS = {area for area, (city, _) in CATALOG_AREAS.items() if area != city}

_WIDE_AREAS = {
    "greater miami",
    "miami area",
    "miami metro",
    "south florida",
    "florida",
}

_ALIASES = {"downtown": "downtown miami", "grove": "coconut grove", "the grove": "coconut grove"}

_TIMEZONES = {
    "America/New_York": "CT DE DC FL GA IN KY ME MD MA MI NH NJ NY NC OH PA RI SC VT VA WV",
    "America/Chicago": "AL AR IL IA KS LA MN MS MO NE ND OK SD TN TX WI",
    "America/Denver": "CO ID MT NM UT WY",
    "America/Phoenix": "AZ",
    "America/Los_Angeles": "CA NV OR WA",
    "America/Anchorage": "AK",
    "Pacific/Honolulu": "HI",
}
_STATE_TIMEZONE = {state: zone for zone, states in _TIMEZONES.items() for state in states.split()}


def normalize(text: str) -> str:
    """Lowercase, without accents, state suffix or repeated spaces."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    plain = re.sub(r"(,\s*(fl|florida|usa)|\s+fl)\.?$", "", plain.strip())
    return re.sub(r"\s+", " ", plain).strip()


_STATE_SUFFIX = re.compile(
    r",\s*(?P<code>[A-Z]{2}|florida)\s*(?=$|[,/]|\s(?:or|and)\s)", re.IGNORECASE
)


def split_places(text: str) -> list[str]:
    """Split "Brickell, Wynwood or Austin, TX" into its places, each one with its state.

    "Brickell, Miami" is a single place, because the second name only says where the first one is.
    People also write "South Beach, Miami", although it is in Miami Beach.
    """

    def keep(match: re.Match[str]) -> str:
        code = state_code(match["code"])
        return f"\0{code} " if code else match[0]

    places: list[str] = []
    for choice in re.split(r"/|\b(?:or|and)\b", _STATE_SUFFIX.sub(keep, text)):
        before: set[str] = set()
        for part in filter(None, map(str.strip, choice.split(","))):
            place = part.replace("\0", ", ").strip()
            areas = areas_for(place)
            around = before < areas or (before <= NEIGHBORHOODS and normalize(place) == "miami")
            if not before or not around:
                places.append(place)
            before = areas
    return places


def areas_for(place: str) -> set[str]:
    """Return the catalog areas meant by a place name, or an empty set if it is unknown.

    "Miami" means the neighborhoods inside the city, "Miami Beach" includes South Beach, and
    "South Florida" means everything.
    """
    name = normalize(place)
    name = _ALIASES.get(name, name)
    if name in _WIDE_AREAS:
        return set(CATALOG_AREAS)
    return {
        area
        for area, (city, county) in CATALOG_AREAS.items()
        if name
        in (normalize(area), normalize(city), normalize(county), f"{normalize(county)} county")
    }


def city_and_state(place: str) -> tuple[str, str | None]:
    """Split "Austin, TX" and turn a known neighborhood into its city.

    External APIs know cities, not neighborhoods, so "Brickell" becomes ("Miami", "FL").
    """
    match = re.match(r"^(.*?)\s*,\s*([A-Za-z]{2}|florida)$", place.strip(), re.IGNORECASE)
    text, state = (match[1], state_code(match[2])) if match else (place.strip(), None)
    name = _ALIASES.get(normalize(text), normalize(text))
    if state in (None, "FL"):
        for area, (city, _) in CATALOG_AREAS.items():
            if name in (normalize(area), normalize(city)):
                return city, "FL"
    return text.title(), state


def state_code(state: str | None) -> str | None:
    """Return a two-letter code, or None when the text is not one."""
    text = (state or "").strip().upper()
    if text == "FLORIDA":
        return "FL"
    return text if text in _STATE_TIMEZONE else None


def timezone_for(state: str | None) -> str:
    """Return the main time zone of a US state. Eastern time is the default."""
    return _STATE_TIMEZONE.get((state or "").strip().upper(), "America/New_York")
