"""Listings and filters written for a model: compact, in English, with gaps made explicit.

Sizes, types and amenities come in the unit and in the words of the customer, the same ones that the
cards on the screen use, so that the model converts and translates nothing.

"not informed" matters as much as the facts. A model that sees a gap named can admit it, while a
model that sees nothing tends to fill it.
"""

from collections.abc import Iterable, Mapping
from datetime import date
from statistics import median

from app.models import Property, SearchCriteria
from app.nlu import Language
from app.texts.formats import (
    AMENITIES,
    PETS,
    SQUARE_METRES_IN_A_FOOT,
    TYPES,
    UTILITIES,
    Text,
    area,
    name,
)

UNKNOWN = "not informed"


def usd(value: float | None) -> str:
    """Write a rent, or say that it is missing."""
    return UNKNOWN if value is None else f"${value:,.0f}"


def _words(items: Iterable[str]) -> str:
    return ", ".join(item.replace("_", " ") for item in items)


def _rooms(count: float | None, name: str) -> str:
    if count is None:
        return f"{name}s {UNKNOWN}"
    if count == 0 and name == "bedroom":
        return "studio"
    return f"{count:g} {name}{'' if count == 1 else 's'}"


def _names(table: dict[str, Text], codes: list[str] | None, language: Language) -> str:
    if codes is None:
        return UNKNOWN
    return ", ".join(name(table, code, language) for code in codes) or "none"


def _pets(listing: Property, language: Language) -> str:
    return _names(PETS, [listing.pet_policy] if listing.pet_policy else None, language)


def _type(listing: Property, language: Language) -> str:
    return name(TYPES, listing.property_type, language) if listing.property_type else UNKNOWN


def short(listing: Property, language: Language) -> str:
    """Return the facts that let someone choose between listings, in one line."""
    parts = [
        listing.formatted_address,
        f"{usd(listing.price)}/month",
        _rooms(listing.bedrooms, "bedroom"),
        _rooms(listing.bathrooms, "bathroom"),
        area(listing.square_footage, language) if listing.square_footage else f"size {UNKNOWN}",
        f"type: {_type(listing, language)}",
        f"pets: {_pets(listing, language)}",
        f"amenities: {_names(AMENITIES, listing.amenities, language)}",
    ]
    return " | ".join(parts)


def one_line(number: int, listing: Property, language: Language) -> str:
    """Return a listing with the number that the customer sees."""
    return f"{number}. {short(listing, language)}"


def result_list(
    ids: list[str], known: Mapping[str, Property], language: Language, first: int = 1
) -> str:
    """Return the numbered results. A listing that disappeared keeps its number."""
    return "\n".join(
        one_line(number, known[key], language) if key in known else f"{number}. no longer available"
        for number, key in enumerate(ids[first - 1 :], first)
    )


def full(listing: Property, today: date, language: Language) -> str:
    """Return everything the source says about a listing, and what it does not say."""
    size = area(listing.square_footage, language) if listing.square_footage else UNKNOWN
    if listing.available_from is None:
        available = UNKNOWN
    elif listing.available_from <= today:
        available = "now"
    else:
        available = f"from {listing.available_from:%B %d, %Y}"
    each = ""
    if listing.price and listing.square_footage:
        per_foot = listing.price / listing.square_footage
        each = f" (${per_foot:.2f} per sq ft)"
        if language != "en":
            each = f" (${per_foot / SQUARE_METRES_IN_A_FOOT:.2f} per m²)"
    lines = [
        f"Address: {listing.formatted_address}",
        f"Rent: {usd(listing.price)}/month{each}",
        f"Type: {_type(listing, language)}",
        f"Rooms: {_rooms(listing.bedrooms, 'bedroom')}, {_rooms(listing.bathrooms, 'bathroom')}",
        f"Size: {size}",
        f"Built in: {listing.year_built or UNKNOWN}",
        f"Amenities: {_names(AMENITIES, listing.amenities, language)}",
        f"Pets: {_pets(listing, language)}",
        "Utilities included in the rent: "
        f"{_names(UTILITIES, listing.utilities_included, language)}",
        f"Lease: {f'{listing.lease_months} months' if listing.lease_months else UNKNOWN}",
        f"Available: {available}",
        f"Days on the market: {UNKNOWN if listing.days_on_market is None else listing.days_on_market}",
        f"Listing office: {_contact(listing)}",
        "Deposit, fees, number and price of parking spaces, furniture, floor, elevator, smoking "
        f"rules, distances and photos: {UNKNOWN}",
    ]
    return "\n".join(lines)


def _contact(listing: Property) -> str:
    for contact in (listing.listing_office, listing.listing_agent):
        if contact:
            found = [contact.name, contact.phone, contact.email, contact.website]
            return ", ".join(filter(None, found)) or UNKNOWN
    return UNKNOWN


def comparison(listing: Property, similar: list[Property]) -> str:
    """Compare the rent with listings of the same area, type and number of bedrooms."""
    rents = [other.price for other in similar if other.price is not None]
    if listing.price is None or len(rents) < 3:
        return "Price comparison: not enough similar listings"
    cheaper = sum(rent < listing.price for rent in rents)
    return (
        f"Price comparison: {len(rents)} other listings of the same type and bedrooms in "
        f"{listing.city} cost from {usd(min(rents))} to {usd(max(rents))}, "
        f"median {usd(median(rents))}. {cheaper} of them are cheaper than this one."
    )


def _span(low: float | None, high: float | None, unit: str = "", prefix: str = "") -> str:
    low_text = f"{prefix}{low:,.0f}{unit}" if low is not None else ""
    high_text = f"{prefix}{high:,.0f}{unit}" if high is not None else ""
    if low is not None and low == high:
        return low_text
    if low is None:
        return f"up to {high_text}"
    return f"{low_text} to {high_text}" if high is not None else f"at least {low_text}"


def filters(criteria: SearchCriteria) -> str:
    """Return the filters in use in one line."""
    found = []
    place = ", ".join(filter(None, (criteria.city, criteria.state)))
    if place:
        found.append(f"place {place}")
    if criteria.property_types:
        found.append(f"type {' or '.join(criteria.property_types)}")
    for field, label, unit, prefix in (
        ("price", "rent", "", "$"),
        ("bedrooms", "bedrooms", "", ""),
        ("bathrooms", "bathrooms", "", ""),
        ("square_footage", "size", " sq ft", ""),
    ):
        low, high = getattr(criteria, f"min_{field}"), getattr(criteria, f"max_{field}")
        if low is not None or high is not None:
            found.append(f"{label} {_span(low, high, unit, prefix)}")
    if criteria.amenities:
        found.append(f"must have {_words(criteria.amenities)}")
    if criteria.pets:
        found.append(f"accepts a {criteria.pets}")
    return "; ".join(found) or "none"
