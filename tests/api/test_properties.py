"""Search and details of listings over HTTP."""

import pytest


async def search(client, **params):
    response = await client.get("/api/properties/search", params=params)
    assert response.status_code == 200, response.text
    return response.json()["data"]


@pytest.mark.parametrize(
    ("params", "holds"),
    [
        ({"minBedrooms": 3}, lambda p: p["bedrooms"] >= 3),
        ({"min_bedrooms": 3}, lambda p: p["bedrooms"] >= 3),
        ({"maxBedrooms": 1}, lambda p: p["bedrooms"] <= 1),
        ({"minBathrooms": 2.5}, lambda p: p["bathrooms"] >= 2.5),
        ({"minSquareFootage": 1500}, lambda p: p["squareFootage"] >= 1500),
        ({"maxPrice": 3000, "minPrice": 2000}, lambda p: 2000 <= p["price"] <= 3000),
        ({"propertyType": "Loft"}, lambda p: p["propertyType"] == "Loft"),
        ({"city": "Brickell"}, lambda p: p["city"] == "Brickell"),
        ({"amenities": ["pool", "gym"]}, lambda p: {"pool", "gym"} <= set(p["amenities"])),
    ],
)
async def test_every_filter_filters(client, params, holds) -> None:
    page = await search(client, limit=100, **params)
    assert 0 < page["total"] < 223
    assert all(holds(listing) for listing in page["items"])


async def test_another_state_has_no_listings(client) -> None:
    assert (await search(client, state="TX"))["total"] == 0


async def test_pages_do_not_repeat_listings(client) -> None:
    first = await search(client, limit=24)
    second = await search(client, limit=24, offset=24)
    assert first["total"] == second["total"] == 223
    assert len(first["items"]) == len(second["items"]) == 24
    assert not {p["id"] for p in first["items"]} & {p["id"] for p in second["items"]}


async def test_orders_the_results(client) -> None:
    prices = [p["price"] for p in (await search(client, limit=100))["items"]]
    assert prices == sorted(prices)
    sizes = [p["squareFootage"] for p in (await search(client, order="largest"))["items"]]
    assert sizes == sorted(sizes, reverse=True)


@pytest.mark.parametrize(
    ("params", "part"),
    [
        ({"bedrooms": 3}, "bedrooms"),
        ({"maxPrice": "cheap"}, "maxPrice"),
        ({"minPrice": 5000, "maxPrice": 1000}, "minimum price"),
        ({"propertyType": "Castle"}, "propertyType"),
        ({"limit": 100000}, "limit"),
        ({"mode": "fake"}, "mode"),
    ],
)
async def test_a_wrong_filter_is_an_error_and_never_ignored(client, params, part) -> None:
    response = await client.get("/api/properties/search", params=params)
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["code"] == "invalid"
    assert part in body["error"]


async def test_live_listings_are_never_replaced_by_fictitious_ones(client) -> None:
    for url in ("/api/properties/search?mode=real", "/api/properties/prop_010?mode=real"):
        response = await client.get(url)
        assert response.status_code == 503
        assert response.json()["data"] is None
        assert "RENTCAST_API_KEY" in response.json()["error"]


async def test_details(client) -> None:
    listing = (await client.get("/api/properties/prop_010")).json()["data"]
    assert listing["id"] == "prop_010"
    assert listing["source"] == "catalogue"
    missing = await client.get("/api/properties/nope")
    assert missing.status_code == 404
    assert missing.json()["code"] == "listing_not_found"
