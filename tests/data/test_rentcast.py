"""RentCast without the network: what is sent, what is kept, and what it costs."""

import httpx
import pytest

from app.data import Database, DataSourceUnavailable, RentCastSource, UnsupportedSearch
from app.models import SearchCriteria
from tests.support import settings

ROW = {
    "formattedAddress": "1 Main St, Austin, TX 78701",
    "addressLine1": "1 Main St",
    "city": "Austin",
    "state": "TX",
    "zipCode": "78701",
    "propertyType": "Single Family",
    "bedrooms": 3,
    "bathrooms": 2.5,
    "squareFootage": 1800,
    "status": "Active",
    "listedDate": "2026-12-01T00:00:00.000Z",
    "daysOnMarket": 24,
    "listingOffice": {"name": "Office", "phone": "5125550100"},
    "history": {"2026-12-01": {"event": "Rental Listing"}},
}


def row(number: int, price: int, **values) -> dict:
    return ROW | {"id": f"home-{number}", "price": price} | values


class FakeRentCast:
    """Answers like the documented API and counts the requests."""

    def __init__(self, *rows: dict) -> None:
        self.rows = list(rows)
        self.requests: list[httpx.Request] = []
        self.failure: int | Exception | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self.failure, Exception):
            raise self.failure
        if self.failure:
            return httpx.Response(self.failure, json={"message": "no"})
        if not self.rows:
            return httpx.Response(404, json={"error": "resource/not-found"})
        name = request.url.path.rsplit("/", 1)[-1]
        by_id = [r for r in self.rows if r["id"] == name]
        return httpx.Response(200, json=by_id[0] if by_id else self.rows)


@pytest.fixture
def api() -> FakeRentCast:
    return FakeRentCast(row(1, 3000), row(2, 2000), row(3, 5000, bedrooms=4))


@pytest.fixture
def clock() -> list[float]:
    return [1_798_000_000.0]


@pytest.fixture
def source(api, clock) -> RentCastSource:
    config = settings(rentcast_api_key="secret-key", rentcast_monthly_limit=3)
    return RentCastSource(
        config,
        Database(":memory:"),
        transport=httpx.MockTransport(api),
        clock=lambda: clock[0],
    )


async def test_sends_the_documented_request(source, api) -> None:
    criteria = SearchCriteria(
        city="Austin, TX", property_type="House", max_price=4000, min_bedrooms=2
    )
    found = await source.search(criteria)
    request = api.requests[0]
    assert request.url.path == "/v1/listings/rental/long-term"
    assert request.headers["X-Api-Key"] == "secret-key"
    assert dict(request.url.params) == {
        "city": "Austin",
        "state": "TX",
        "status": "Active",
        "limit": "500",
        "propertyType": "Single Family",
        "price": "*:4000",
        "bedrooms": "2:*",
    }
    assert [p.id for p in found] == ["home-2", "home-1"]
    assert found[0].property_type == "House"
    assert found[0].source == "rentcast"
    assert found[0].listing_office.name == "Office"
    assert found[0].amenities is None  # RentCast does not publish them


async def test_a_narrower_search_costs_nothing(source, api) -> None:
    await source.search(SearchCriteria(city="Austin, TX"))
    assert len(await source.search(SearchCriteria(city="Austin, TX", max_price=2500))) == 1
    assert len(await source.search(SearchCriteria(city="Austin, TX", min_bedrooms=4))) == 1
    assert len(api.requests) == 1
    assert source.usage()["requests"] == 1


async def test_apartments_and_condos_come_in_one_request(source, api) -> None:
    await source.search(SearchCriteria(city="Austin, TX", property_type="Apartment"))
    assert api.requests[0].url.params["propertyType"] == "Apartment|Condo"
    await source.search(SearchCriteria(city="Austin, TX", property_type="Condo"))
    assert len(api.requests) == 1
    await source.search(SearchCriteria(city="Austin, TX", property_type="House"))
    assert len(api.requests) == 2


async def test_a_wider_search_asks_again(source, api) -> None:
    await source.search(SearchCriteria(city="Austin, TX", max_price=2500))
    await source.search(SearchCriteria(city="Austin, TX", max_price=9000))
    assert len(api.requests) == 2


async def test_stops_before_the_paid_requests(source, api) -> None:
    for city in ("Austin, TX", "Dallas, TX", "Houston, TX"):
        await source.search(SearchCriteria(city=city))
    with pytest.raises(DataSourceUnavailable, match="limit of 3"):
        await source.search(SearchCriteria(city="El Paso, TX"))
    assert len(api.requests) == 3
    assert len(await source.search(SearchCriteria(city="Austin, TX"))) == 3  # still in the cache


async def test_no_results_is_not_an_error(source, api) -> None:
    api.rows = []
    assert await source.search(SearchCriteria(city="Austin, TX")) == []


@pytest.mark.parametrize(
    ("failure", "message", "counted"),
    [
        (401, "refused the API key", 1),
        (403, "refused the API key", 1),
        (429, "too many requests", 1),
        (500, "having problems", 1),
        (httpx.ReadTimeout("slow"), "did not respond in time", 1),
        (httpx.ConnectError("down"), "could not be reached", 0),
    ],
)
async def test_failures_are_reported_and_never_hidden(
    source, api, failure, message: str, counted: int
) -> None:
    api.failure = failure
    with pytest.raises(DataSourceUnavailable, match=message):
        await source.search(SearchCriteria(city="Austin, TX"))
    assert source.usage()["requests"] == counted


async def test_random_ids_cannot_spend_the_quota(source, api) -> None:
    assert await source.get("anything") is None
    assert api.requests == []


async def test_an_old_copy_is_refreshed_once(source, api, clock) -> None:
    await source.search(SearchCriteria(city="Austin, TX"))
    clock[0] += 25 * 3600
    api.rows[0]["price"] = 2900
    assert (await source.get("home-1")).price == 2900
    assert (await source.get("home-1")).price == 2900
    assert len(api.requests) == 2


async def test_an_old_copy_is_better_than_nothing(source, api, clock) -> None:
    await source.search(SearchCriteria(city="Austin, TX"))
    clock[0] += 25 * 3600
    api.failure = 500
    assert (await source.get("home-1")).price == 3000


async def test_known_and_similar_listings_are_free(source, api) -> None:
    await source.search(SearchCriteria(city="Austin, TX"))
    known = await source.known(["home-3", "nope", "home-1"])
    assert list(known) == ["home-3", "home-1"]
    assert [p.id for p in await source.similar(known["home-1"])] == ["home-2"]
    assert len(api.requests) == 1


async def test_a_broken_row_does_not_lose_the_others(source, api) -> None:
    api.rows.append(row(4, 1000, city=None))
    assert len(await source.search(SearchCriteria(city="Austin, TX"))) == 3


@pytest.mark.parametrize(
    ("criteria", "message"),
    [
        ({"city": "Springfield"}, "Which state"),
        ({"city": "Miami, Austin"}, "one city at a time"),
        ({"city": "Miami", "property_type": "Loft"}, "not classified as loft"),
    ],
)
async def test_explains_searches_it_cannot_run(source, api, criteria, message: str) -> None:
    with pytest.raises(UnsupportedSearch, match=message):
        await source.search(SearchCriteria(**criteria))
    assert api.requests == []


async def test_a_neighborhood_becomes_its_city(source, api) -> None:
    await source.search(SearchCriteria(city="Brickell"))
    assert api.requests[0].url.params["city"] == "Miami"
    assert api.requests[0].url.params["state"] == "FL"


def test_needs_a_key() -> None:
    with pytest.raises(ValueError, match="RENTCAST_API_KEY"):
        RentCastSource(settings(), Database(":memory:"))
