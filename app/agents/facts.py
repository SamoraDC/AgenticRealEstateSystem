"""Listings and filters written for a model: compact, and with gaps made explicit.

Sizes, types and amenities are written as in the cards on the screen, so that the model and the
page call everything by the same name.

"not specified" matters as much as the facts. A model that sees a gap named can admit it, while a
model that sees nothing tends to fill it.
"""

from collections.abc import Iterable, Mapping
from datetime import date
from statistics import median

from app.models import Property, SearchCriteria
from app.texts.formats import AMENITIES, PETS, TYPES, UTILITIES, area, name

UNKNOWN = "not specified"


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


def _names(table: Mapping[str, str], codes: list[str] | None) -> str:
    if codes is None:
        return UNKNOWN
    return ", ".join(name(table, code) for code in codes) or "none"


def _pets(listing: Property) -> str:
    return _names(PETS, [listing.pet_policy] if listing.pet_policy else None)


def _type(listing: Property) -> str:
    return name(TYPES, listing.property_type) if listing.property_type else UNKNOWN


def short(listing: Property) -> str:
    """Return the facts that let someone choose between listings, in one line."""
    parts = [
        listing.formatted_address,
        f"{usd(listing.price)}/month",
        _rooms(listing.bedrooms, "bedroom"),
        _rooms(listing.bathrooms, "bathroom"),
        area(listing.square_footage) if listing.square_footage else f"size {UNKNOWN}",
        f"type: {_type(listing)}",
        f"pets: {_pets(listing)}",
        f"amenities: {_names(AMENITIES, listing.amenities)}",
    ]
    return " | ".join(parts)


def one_line(number: int, listing: Property) -> str:
    """Return a listing with the number that the customer sees."""
    return f"{number}. {short(listing)}"


def result_list(ids: list[str], known: Mapping[str, Property], first: int = 1) -> str:
    """Return the numbered results. A listing that disappeared keeps its number."""
    return "\n".join(
        one_line(number, known[key]) if key in known else f"{number}. no longer available"
        for number, key in enumerate(ids[first - 1 :], first)
    )


def full(listing: Property, today: date) -> str:
    """Return everything the source says about a listing, and what it does not say."""
    size = area(listing.square_footage) if listing.square_footage else UNKNOWN
    if listing.available_from is None:
        available = UNKNOWN
    elif listing.available_from <= today:
        available = "now"
    else:
        available = f"from {listing.available_from:%B %d, %Y}"
    each = ""
    if listing.price and listing.square_footage:
        each = f" (${listing.price / listing.square_footage:.2f} per sq ft)"
    lines = [
        f"Address: {listing.formatted_address}",
        f"Rent: {usd(listing.price)}/month{each}",
        f"Type: {_type(listing)}",
        f"Rooms: {_rooms(listing.bedrooms, 'bedroom')}, {_rooms(listing.bathrooms, 'bathroom')}",
        f"Size: {size}",
        f"Built in: {listing.year_built or UNKNOWN}",
        f"Amenities: {_names(AMENITIES, listing.amenities)}",
        f"Pets: {_pets(listing)}",
        f"Utilities included in the rent: {_names(UTILITIES, listing.utilities_included)}",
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
    middle = median(rents)
    side = "below" if listing.price < middle else "above" if listing.price > middle else "at"
    cheaper = sum(rent < listing.price for rent in rents)
    more = sum(rent > listing.price for rent in rents)
    # Weak models draw the wrong conclusion from the numbers alone, so it is written here.
    return (
        f"Price comparison: {len(rents)} other listings of the same type and number of bedrooms in "
        f"{listing.city} rent for {usd(min(rents))} to {usd(max(rents))}/month, median "
        f"{usd(middle)}/month. At {usd(listing.price)}/month this one is {side} the median "
        f"(cheaper listings: {cheaper}, more expensive: {more})."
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
