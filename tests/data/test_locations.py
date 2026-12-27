"""Places as people write them."""

import pytest

from app.data.locations import areas_for, city_and_state, split_places, timezone_for


@pytest.mark.parametrize(
    ("text", "places"),
    [
        ("Miami", ["Miami"]),
        ("Austin, TX", ["Austin, TX"]),
        ("austin, tx", ["austin, TX"]),
        ("Portland, OR", ["Portland, OR"]),
        ("Miami, FL, Austin, TX", ["Miami, FL", "Austin, TX"]),
        ("Miami Beach, Florida", ["Miami Beach, FL"]),
        ("Brickell, Wynwood or Aventura", ["Brickell", "Wynwood", "Aventura"]),
        ("Miami, or Austin", ["Miami", "Austin"]),
        ("Hollywood and Fort Lauderdale", ["Hollywood", "Fort Lauderdale"]),
        # A neighborhood followed by its city is one place
        ("Brickell, Miami", ["Brickell"]),
        ("Brickell, Miami, FL", ["Brickell"]),
        ("South Beach, Miami", ["South Beach"]),
        ("Brickell, Miami Beach", ["Brickell", "Miami Beach"]),
        ("South Beach, Miami Beach or Wynwood, Miami", ["South Beach", "Wynwood"]),
        ("Brickell or Miami", ["Brickell", "Miami"]),
        ("Austin, Miami", ["Austin", "Miami"]),
        ("", []),
    ],
)
def test_splits_places_and_keeps_their_state(text: str, places: list[str]) -> None:
    assert split_places(text) == places


def test_a_name_means_what_people_mean() -> None:
    assert "Brickell" in areas_for("Miami")
    assert "Miami Beach" not in areas_for("Miami")
    assert areas_for("miami beach, FL") == {"Miami Beach", "South Beach"}
    assert areas_for("downtown") == {"Downtown Miami"}
    assert areas_for("Austin, TX") == set()


def test_apis_receive_cities() -> None:
    assert city_and_state("Miami") == ("Miami", "FL")
    assert city_and_state("Brickell") == ("Miami", "FL")
    assert city_and_state("Hollywood, CA") == ("Hollywood", "CA")
    assert city_and_state("austin, TX") == ("Austin", "TX")
    assert city_and_state("Springfield") == ("Springfield", None)


def test_time_zone_of_the_property() -> None:
    assert timezone_for("FL") == "America/New_York"
    assert timezone_for("TX") == "America/Chicago"
    assert timezone_for(None) == "America/New_York"
