"""Listings and filters written for a model: compact, in English, with gaps made explicit.

"not informed" matters as much as the facts. A model that sees a gap named can admit it, while a
model that sees nothing tends to fill it.
"""

from collections.abc import Iterable, Mapping
from datetime import date
from statistics import median

from app.models import Property, SearchCriteria

UNKNOWN = "not informed"

_PETS = {
    "no_pets": "no pets",
    "dogs_allowed": "dogs only",
    "cats_allowed": "cats only",
    "dogs_and_cats_allowed": "dogs and cats",
    "small_pets_allowed": "small pets only",
}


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


def pets(listing: Property) -> str:
    """Return the pet policy in plain words."""
    if listing.pet_policy is None:
        return UNKNOWN
    return _PETS.get(listing.pet_policy, listing.pet_policy)


def short(listing: Property) -> str:
    """Return the facts that let someone choose between listings, in one line."""
    parts = [
        listing.formatted_address,
        f"{usd(listing.price)}/month",
        _rooms(listing.bedrooms, "bedroom"),
        _rooms(listing.bathrooms, "bathroom"),
        f"{listing.square_footage:,.0f} sq ft" if listing.square_footage else f"size {UNKNOWN}",
        listing.property_type or f"type {UNKNOWN}",
        f"pets: {pets(listing)}",
    ]
    if listing.amenities:
        parts.append(_words(listing.amenities))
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
    size = f"{listing.square_footage:,.0f} sq ft" if listing.square_footage else UNKNOWN
    if listing.available_from is None:
        available = UNKNOWN
    elif listing.available_from <= today:
        available = "now"
    else:
        available = f"from {listing.available_from:%B %d, %Y}"
    per_foot = (
        f" (${listing.price / listing.square_footage:.2f} per sq ft)"
        if listing.price and listing.square_footage
        else ""
    )
    if listing.utilities_included is None:
        utilities = UNKNOWN
    else:
        utilities = _words(listing.utilities_included) or "none"
    lines = [
        f"Address: {listing.formatted_address}",
        f"Rent: {usd(listing.price)}/month{per_foot}",
        f"Type: {listing.property_type or UNKNOWN}",
        f"Rooms: {_rooms(listing.bedrooms, 'bedroom')}, {_rooms(listing.bathrooms, 'bathroom')}",
        f"Size: {size}",
        f"Built in: {listing.year_built or UNKNOWN}",
        f"Amenities: {UNKNOWN if listing.amenities is None else _words(listing.amenities)}",
        f"Pets: {pets(listing)}",
        f"Utilities included in the rent: {utilities}",
        f"Lease: {f'{listing.lease_months} months' if listing.lease_months else UNKNOWN}",
        f"Available: {available}",
        f"Days on the market: {UNKNOWN if listing.days_on_market is None else listing.days_on_market}",
        f"Listing office: {_contact(listing)}",
        "Deposit, fees, parking price, furniture and floor: not informed",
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
    if criteria.property_type:
        found.append(f"type {criteria.property_type}")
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
