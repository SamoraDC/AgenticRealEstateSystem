"""Local catalogue used in demo mode: 223 fictitious listings around Miami."""

import json
from collections.abc import Iterable
from functools import cached_property
from pathlib import Path
from typing import Any

from app.models import Property, SearchCriteria
from config.settings import DataMode

from .locations import CATALOGUE_AREAS
from .source import cheapest_first, is_similar, matches

FIXTURE = Path(__file__).parent / "fixtures" / "properties.json"


def _to_property(row: dict[str, Any]) -> Property:
    address, city, state, zip_code = row["address"], row["city"], row["state"], row["zip_code"]
    return Property(
        id=row["id"],
        formatted_address=f"{address}, {city}, {state} {zip_code}",
        address_line1=address,
        city=city,
        state=state,
        zip_code=zip_code,
        county=CATALOGUE_AREAS[city][1] if city in CATALOGUE_AREAS else None,
        latitude=row["latitude"],
        longitude=row["longitude"],
        property_type=row["property_type"],
        price=row["price"],
        bedrooms=row["bedrooms"],
        bathrooms=row["bathrooms"],
        square_footage=row["square_feet"],
        listed_date=row["created_at"][:10],
        available_from=row["available_date"],
        lease_months=int(row["lease_duration"]),
        description=row["description"],
        amenities=row["amenities"],
        pet_policy=row["pet_policy"],
        utilities_included=row["utilities_included"],
        source="catalogue",
    )


class LocalCatalogue:
    """Listings read once from a JSON file and kept in memory."""

    mode: DataMode = "mock"
    costs_quota = False
    areas = tuple(CATALOGUE_AREAS)

    def __init__(self, path: Path = FIXTURE) -> None:
        self._path = path

    @cached_property
    def _listings(self) -> dict[str, Property]:
        rows = json.loads(self._path.read_text(encoding="utf-8"))
        return {row["id"]: _to_property(row) for row in rows}

    async def search(self, criteria: SearchCriteria) -> list[Property]:
        """Return every listing that matches, cheapest first."""
        return cheapest_first(p for p in self._listings.values() if matches(p, criteria))

    async def get(self, property_id: str) -> Property | None:
        """Return one listing, or None if it does not exist."""
        return self._listings.get(property_id)

    async def known(self, property_ids: Iterable[str]) -> dict[str, Property]:
        """Return the listings that exist, by id."""
        return {key: self._listings[key] for key in property_ids if key in self._listings}

    async def similar(self, listing: Property) -> list[Property]:
        """Return listings of the same area, type and size."""
        return [p for p in self._listings.values() if is_similar(listing, p)]
