"""RentCast client built around its small free plan (50 requests a month).

One request can bring up to 500 listings, so a search asks for a whole price and bedroom range
and keeps the answer. Any later search that fits inside a kept answer is served from SQLite:
"now with a pool", "cheaper", "the second one" cost nothing.
"""

import asyncio
import json
import logging
import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ValidationError

from app.models import Property, SearchCriteria
from config import Settings
from config.settings import DataMode

from .database import Database
from .locations import city_and_state, split_places, state_code
from .source import (
    DataSourceUnavailable,
    UnsupportedSearch,
    cheapest_first,
    is_similar,
    matches,
)

logger = logging.getLogger(__name__)

_PATH = "/listings/rental/long-term"
_PAGE = 500
_TYPES = {
    "Apartment": "Apartment",
    "Condo": "Condo",
    "House": "Single Family",
    "Townhouse": "Townhouse",
    "Multi-Family": "Multi-Family",
    "Manufactured": "Manufactured",
}


class ListingQuery(BaseModel, frozen=True):
    """The part of a search that RentCast filters on its side."""

    city: str
    state: str
    property_type: str | None = None  # "Apartment|Condo" means either of them
    min_price: int | float | None = None
    max_price: int | float | None = None
    min_bedrooms: int | float | None = None
    max_bedrooms: int | float | None = None

    def covers(self, other: "ListingQuery") -> bool:
        """Tell whether every listing wanted by ``other`` is also wanted by this query."""
        if (self.city, self.state) != (other.city, other.state):
            return False
        wanted = set((other.property_type or "").split("|"))
        if self.property_type and not wanted <= set(self.property_type.split("|")):
            return False
        for name in ("price", "bedrooms"):
            low, other_low = getattr(self, f"min_{name}"), getattr(other, f"min_{name}")
            high, other_high = getattr(self, f"max_{name}"), getattr(other, f"max_{name}")
            if low is not None and (other_low is None or other_low < low):
                return False
            if high is not None and (other_high is None or other_high > high):
                return False
        return True

    def params(self) -> dict[str, str | int]:
        """Return the query string that RentCast expects."""
        params: dict[str, str | int] = {
            "city": self.city,
            "state": self.state,
            "status": "Active",
            "limit": _PAGE,
        }
        if self.property_type:
            params["propertyType"] = self.property_type
        for name in ("price", "bedrooms"):
            low, high = getattr(self, f"min_{name}"), getattr(self, f"max_{name}")
            if low is not None and low == high:
                params[name] = f"{low:g}"
            elif low is not None or high is not None:
                params[name] = ":".join("*" if v is None else f"{v:g}" for v in (low, high))
        return params


def _to_property(row: dict[str, Any]) -> Property:
    row = {key: value for key, value in row.items() if key != "source"}
    if row.get("listedDate"):
        row["listedDate"] = str(row["listedDate"])[:10]
    row.setdefault("addressLine1", row.get("formattedAddress"))
    if row.get("propertyType") == "Apartment" and row.get("bedrooms") == 0:
        row["propertyType"] = "Studio"
    return Property.model_validate(row | {"source": "rentcast"})


class RentCastSource:
    """Active long-term rentals from RentCast."""

    mode: DataMode = "real"
    costs_quota = True
    areas: tuple[str, ...] = ()

    def __init__(
        self,
        settings: Settings,
        database: Database,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if settings.rentcast_api_key is None:
            raise ValueError("RENTCAST_API_KEY is not configured")
        self._settings = settings
        self._database = database
        self._clock = clock
        self._lock = asyncio.Lock()
        self._client = httpx.AsyncClient(
            base_url=settings.rentcast_base_url,
            headers={
                "X-Api-Key": settings.rentcast_api_key.get_secret_value(),
                "Accept": "application/json",
            },
            timeout=20,
            transport=transport,
        )

    async def search(self, criteria: SearchCriteria) -> list[Property]:
        """Return every listing that matches, cheapest first."""
        query = self._to_query(criteria)
        async with self._lock:  # two equal searches at once must cost one request
            listings = self._cached_search(query)
            if listings is None:
                listings = await self._fetch(query)
        return cheapest_first(p for p in listings if matches(p, criteria, check_city=False))

    async def get(self, property_id: str) -> Property | None:
        """Return a listing seen in a search, refreshing it when the copy is old.

        Unknown ids are not looked up: otherwise anyone could spend the quota with random ids.
        """
        with self._database.transaction() as db:
            row = db.execute(
                "SELECT payload, fetched_at FROM rentcast_listings WHERE id = ?", (property_id,)
            ).fetchone()
        if row is None:
            return None
        known = Property.model_validate_json(row["payload"])
        if row["fetched_at"] > self._oldest_valid():
            return known
        try:
            answer = await self._request(f"{_PATH}/{quote(property_id, safe='')}")
        except DataSourceUnavailable as error:
            logger.warning("Showing an old copy of a RentCast listing: %s", error)
            return known
        if not isinstance(answer, dict):
            return None
        fresh = _to_property(answer)
        self._store([fresh])
        return fresh

    async def known(self, property_ids: Iterable[str]) -> dict[str, Property]:
        """Return the copies of listings seen in earlier searches, however old they are."""
        return self._copies(property_ids)

    async def similar(self, listing: Property) -> list[Property]:
        """Return listings of the same area, type and size among the ones already downloaded."""
        with self._database.transaction() as db:
            rows = db.execute(
                "SELECT payload FROM rentcast_listings WHERE fetched_at > ?",
                (self._oldest_valid(),),
            ).fetchall()
        kept = (Property.model_validate_json(row["payload"]) for row in rows)
        return [other for other in kept if is_similar(listing, other)]

    def usage(self) -> dict[str, Any]:
        """Return how much of the monthly allowance was used."""
        month = self._month()
        with self._database.transaction() as db:
            row = db.execute(
                "SELECT requests FROM rentcast_usage WHERE month = ?", (month,)
            ).fetchone()
        used = row["requests"] if row else 0
        return {"month": month, "requests": used, "limit": self._settings.rentcast_monthly_limit}

    async def close(self) -> None:
        """Close the HTTP connections."""
        await self._client.aclose()

    # Query building

    def _to_query(self, criteria: SearchCriteria) -> ListingQuery:
        places = split_places(criteria.city or "") or [self._settings.rentcast_default_city]
        cities = {city_and_state(place) for place in places}
        if len({city for city, _ in cities}) > 1:
            raise UnsupportedSearch("Live listings can be searched in one city at a time.")
        city, state = cities.pop()
        state = state_code(criteria.state) or state
        if state is None:
            if criteria.city:
                raise UnsupportedSearch(f"Which state is {city} in? For example: {city}, TX.")
            state = self._settings.rentcast_default_state

        kinds, low, high = criteria.property_types, criteria.min_bedrooms, criteria.max_bedrooms
        if kinds == ("Studio",):
            kinds, low, high = (), 0, 0
        for kind in kinds:
            if kind not in _TYPES:
                raise UnsupportedSearch(f"Live listings are not classified as {kind.lower()}.")
        return ListingQuery(
            city=city,
            state=state,
            property_type="|".join(_TYPES[kind] for kind in kinds) or None,
            min_price=criteria.min_price,
            max_price=criteria.max_price,
            min_bedrooms=low,
            max_bedrooms=high,
        )

    # Cache

    def _oldest_valid(self) -> float:
        return self._clock() - self._settings.rentcast_cache_hours * 3600

    def _cached_search(self, wanted: ListingQuery) -> list[Property] | None:
        with self._database.transaction() as db:
            db.execute(
                "DELETE FROM rentcast_queries WHERE fetched_at <= ?", (self._oldest_valid(),)
            )
            for row in db.execute("SELECT query, complete, ids FROM rentcast_queries"):
                kept = ListingQuery.model_validate_json(row["query"])
                if kept == wanted or (row["complete"] and kept.covers(wanted)):
                    return list(self._copies(json.loads(row["ids"])).values())
        return None

    def _copies(self, property_ids: Iterable[str]) -> dict[str, Property]:
        ids = list(property_ids)
        marks = ",".join("?" * len(ids))
        with self._database.transaction() as db:
            rows = db.execute(
                f"SELECT payload FROM rentcast_listings WHERE id IN ({marks})", ids
            ).fetchall()
        found = (Property.model_validate_json(row["payload"]) for row in rows)
        by_id = {listing.id: listing for listing in found}
        return {key: by_id[key] for key in ids if key in by_id}

    def _store(self, listings: list[Property], query: ListingQuery | None = None) -> None:
        now = self._clock()
        with self._database.transaction() as db:
            db.executemany(
                "INSERT OR REPLACE INTO rentcast_listings VALUES (?, ?, ?)",
                [(p.id, p.model_dump_json(), now) for p in listings],
            )
            if query is not None:
                db.execute(
                    "INSERT OR REPLACE INTO rentcast_queries VALUES (?, ?, ?, ?)",
                    (
                        query.model_dump_json(),
                        len(listings) < _PAGE,
                        json.dumps([p.id for p in listings]),
                        now,
                    ),
                )

    # HTTP

    async def _fetch(self, query: ListingQuery) -> list[Property]:
        rows = await self._request(_PATH, query.params())
        listings = []
        for row in rows if isinstance(rows, list) else []:
            try:
                listings.append(_to_property(row))
            except ValidationError as error:
                logger.warning("Ignoring a RentCast listing with %d errors", error.error_count())
        self._store(listings, query)
        return listings

    def _month(self) -> str:
        return datetime.fromtimestamp(self._clock(), UTC).strftime("%Y-%m")

    def _count_request(self, amount: int) -> None:
        """Count before sending: RentCast charges for requests above the free allowance."""
        month, limit = self._month(), self._settings.rentcast_monthly_limit
        with self._database.transaction() as db:
            db.execute("INSERT OR IGNORE INTO rentcast_usage VALUES (?, 0)", (month,))
            used = db.execute(
                "SELECT requests FROM rentcast_usage WHERE month = ?", (month,)
            ).fetchone()["requests"]
            if amount > 0 and used >= limit:
                raise DataSourceUnavailable(
                    f"The limit of {limit} live searches for this month was reached."
                )
            db.execute(
                "UPDATE rentcast_usage SET requests = requests + ? WHERE month = ?", (amount, month)
            )

    async def _request(self, path: str, params: dict[str, str | int] | None = None) -> Any:
        self._count_request(+1)
        try:
            response = await self._client.get(path, params=params)
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            self._count_request(-1)  # it never left this machine
            raise DataSourceUnavailable("RentCast could not be reached.") from error
        except httpx.HTTPError as error:
            raise DataSourceUnavailable("RentCast did not respond in time.") from error

        if response.status_code == 404:
            return []  # RentCast says "no results" with a 404
        if response.status_code in (401, 403):
            raise DataSourceUnavailable("RentCast refused the API key.")
        if response.status_code == 429:
            raise DataSourceUnavailable("RentCast is receiving too many requests. Try again soon.")
        if response.is_error:
            logger.error("RentCast answered %d", response.status_code)
            raise DataSourceUnavailable("RentCast is having problems right now.")
        try:
            return response.json()
        except json.JSONDecodeError as error:
            raise DataSourceUnavailable("RentCast sent an answer that is not JSON.") from error
