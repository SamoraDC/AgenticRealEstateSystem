"""What every source of listings offers, and the filtering they share."""

from collections.abc import Iterable
from datetime import date
from typing import Literal, Protocol

from app.models import Property, SearchCriteria
from config.settings import DataMode

from .locations import areas_for, normalize, split_places, state_code

SortOrder = Literal["cheapest", "largest", "newest"]

_PETS_ACCEPTED = {
    "dog": {"dogs_allowed", "dogs_and_cats_allowed", "small_pets_allowed"},
    "cat": {"cats_allowed", "dogs_and_cats_allowed", "small_pets_allowed"},
}


class DataSourceError(Exception):
    """The source could not answer. The message is safe to show to the customer."""


class DataSourceUnavailable(DataSourceError):
    """Not configured, refused, out of quota or offline."""


class UnsupportedSearch(DataSourceError):
    """The source works, but cannot run this particular search."""


class PropertySource(Protocol):
    """A place where listings come from."""

    mode: DataMode
    costs_quota: bool
    areas: tuple[str, ...]  # empty when the source is not limited to a list of places

    async def search(self, criteria: SearchCriteria) -> list[Property]:
        """Return every listing that matches, cheapest first."""

    async def get(self, property_id: str) -> Property | None:
        """Return one listing, or None if it does not exist."""

    async def known(self, property_ids: Iterable[str]) -> dict[str, Property]:
        """Return the listings already seen, by id, without spending any quota."""

    async def similar(self, listing: Property) -> list[Property]:
        """Return listings of the same area, type and size, without spending any quota."""


def is_similar(listing: Property, other: Property) -> bool:
    """Tell whether two different listings can be compared with each other."""
    return (
        listing.id != other.id
        and listing.city == other.city
        and listing.state == other.state
        and listing.property_type == other.property_type
        and listing.bedrooms == other.bedrooms
        and other.price is not None
    )


def _within(value: float | None, low: float | None, high: float | None) -> bool:
    if low is None and high is None:
        return True
    if value is None:
        return False
    return (low is None or value >= low) and (high is None or value <= high)


def in_place(listing: Property, city: str) -> bool:
    """Tell whether the listing is in one of the places named in ``city``."""
    where = normalize(listing.city)
    for place in split_places(city):
        areas = {normalize(area) for area in areas_for(place)}
        if where in areas or (not areas and normalize(place) == where):
            return True
    return False


def matches(listing: Property, criteria: SearchCriteria, *, check_city: bool = True) -> bool:
    """Apply the filters. Facts missing from the listing never satisfy a numeric filter.

    Amenities and pets are different: when the source does not publish them at all, the listing
    is kept and :func:`unverified_filters` reports that the filter could not be checked.
    """
    if check_city and criteria.city and not in_place(listing, criteria.city):
        return False
    if criteria.state:
        wanted = state_code(criteria.state) or criteria.state.strip().upper()
        if listing.state.upper() != wanted:
            return False
    if criteria.property_types and listing.property_type not in criteria.property_types:
        return False
    if listing.amenities is not None and not set(criteria.amenities) <= set(listing.amenities):
        return False
    if criteria.pets and listing.pet_policy is not None:
        accepted = listing.pet_policy in _PETS_ACCEPTED[criteria.pets]
        if not accepted:
            return False
    return (
        _within(listing.price, criteria.min_price, criteria.max_price)
        and _within(listing.bedrooms, criteria.min_bedrooms, criteria.max_bedrooms)
        and _within(listing.bathrooms, criteria.min_bathrooms, criteria.max_bathrooms)
        and _within(
            listing.square_footage, criteria.min_square_footage, criteria.max_square_footage
        )
    )


def cheapest_first(listings: Iterable[Property]) -> list[Property]:
    """Sort by rent, leaving listings without a price at the end."""
    return sorted(listings, key=lambda p: (p.price is None, p.price or 0, p.id))


def in_order(listings: list[Property], order: SortOrder) -> list[Property]:
    """Sort listings that a source already returned from the cheapest."""
    if order == "largest":
        return sorted(listings, key=lambda p: -(p.square_footage or 0))
    if order == "newest":
        return sorted(listings, key=lambda p: p.listed_date or date.min, reverse=True)
    return listings


def unverified_filters(listings: Iterable[Property], criteria: SearchCriteria) -> list[str]:
    """Name the filters that the listings carry no data to check."""
    listings = list(listings)
    missing = []
    if criteria.amenities and any(p.amenities is None for p in listings):
        missing.append("amenities")
    if criteria.pets and any(p.pet_policy is None for p in listings):
        missing.append("pets")
    return missing
