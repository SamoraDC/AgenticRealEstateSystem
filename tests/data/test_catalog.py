"""Every filter of the interface must change the results. In the old version most did not."""

import pytest

from app.data import LocalCatalog
from app.models import SearchCriteria

CATALOG = LocalCatalog()


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, 223),
        ({"city": "Miami"}, 95),
        ({"city": "Miami Beach, FL"}, 55),
        ({"city": "South Florida"}, 223),
        ({"city": "Brickell or Wynwood"}, 50),
        ({"city": "Brickell"}, 35),
        ({"city": "Brickell, Miami"}, 35),
        ({"city": "Miami-Dade County"}, 198),
        ({"city": "Austin"}, 0),
        ({"state": "TX"}, 0),
        ({"min_bedrooms": 3}, 77),
        ({"max_bedrooms": 0}, 26),
        ({"min_bathrooms": 4}, 18),
        ({"property_type": "studio"}, 26),
        ({"min_square_footage": 3000}, 12),
        ({"amenities": ["ocean_view"], "pets": "cat"}, 44),
    ],
)
async def test_filters_narrow_the_results(filters: dict, expected: int) -> None:
    assert len(await CATALOG.search(SearchCriteria(**filters))) == expected


async def test_results_really_match_and_come_cheapest_first() -> None:
    criteria = SearchCriteria(city="Miami", min_price=3000, max_price=6000, min_bedrooms=2)
    found = await CATALOG.search(criteria)
    assert found
    assert all(3000 <= p.price <= 6000 and p.bedrooms >= 2 for p in found)
    assert [p.price for p in found] == sorted(p.price for p in found)


async def test_unknown_facts_stay_unknown() -> None:
    listing = await CATALOG.get("prop_001")
    assert listing.year_built is None
    assert listing.listing_office is None
    assert await CATALOG.get("does-not-exist") is None


async def test_similar_listings_have_the_same_area_type_and_bedrooms() -> None:
    listing = await CATALOG.get("prop_001")
    similar = await CATALOG.similar(listing)
    assert similar
    assert listing.id not in {other.id for other in similar}
    assert {(p.city, p.property_type, p.bedrooms) for p in similar} == {
        (listing.city, listing.property_type, listing.bedrooms)
    }


async def test_who_asks_for_an_apartment_also_sees_the_condos() -> None:
    source = LocalCatalog()
    apartments = await source.search(SearchCriteria(city="Brickell", property_type="Apartment"))
    assert {p.property_type for p in apartments} == {"Apartment", "Condo"}
    condos = await source.search(SearchCriteria(city="Brickell", property_type="Condo"))
    assert {p.property_type for p in condos} == {"Condo"}


def test_impossible_ranges_are_refused() -> None:
    with pytest.raises(ValueError, match="minimum price is greater"):
        SearchCriteria(min_price=3000, max_price=1000)
