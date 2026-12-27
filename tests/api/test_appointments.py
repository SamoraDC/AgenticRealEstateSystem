"""Requests to visit a property over HTTP. Today is Friday, 2026-12-25."""

import asyncio

import pytest

VISIT = {
    "propertyId": "prop_010",
    "clientName": "Jane Smith",
    "clientEmail": "jane@example.com",
    "clientPhone": "+1 305 555 0100",
    "preferredDate": "2026-12-29",
    "preferredTime": "10:00",
}


async def test_requests_reads_and_cancels_a_visit(client) -> None:
    created = await client.post("/api/appointments", json=VISIT)
    assert created.status_code == 201
    visit = created.json()["data"]
    assert visit["status"] == "pending"
    assert visit["scheduledTime"] == "10:00"
    assert visit["timezone"] == "America/New_York"
    assert len(visit["id"]) > 20

    url = f"/api/appointments/{visit['id']}"
    assert (await client.get(url)).json()["data"] == visit
    assert (await client.delete(url)).json()["data"]["status"] == "cancelled"
    assert (await client.post("/api/appointments", json=VISIT)).status_code == 201


async def test_two_people_cannot_have_the_same_hour(client) -> None:
    answers = await asyncio.gather(
        *(client.post("/api/appointments", json=VISIT) for _ in range(5))
    )
    assert sorted(answer.status_code for answer in answers) == [201, 409, 409, 409, 409]
    refused = next(answer.json() for answer in answers if answer.status_code == 409)
    assert refused["code"] == "taken"


@pytest.mark.parametrize(
    ("change", "status", "code"),
    [
        ({"preferredDate": "2020-02-31"}, 422, "invalid"),
        ({"preferredDate": "2020-02-20"}, 422, "past"),
        ({"preferredDate": "2026-12-27"}, 422, "closed"),
        ({"preferredDate": "2027-01-01"}, 422, "closed"),
        ({"preferredDate": "2027-12-01"}, 422, "too_far"),
        ({"preferredTime": "03:00"}, 422, "not_offered"),
        ({"propertyId": "does-not-exist"}, 404, "listing_not_found"),
        ({"clientEmail": "nobody"}, 422, "invalid"),
        ({"clientPhone": "call me"}, 422, "invalid"),
        ({"clientName": ""}, 422, "invalid"),
    ],
)
async def test_refuses_what_cannot_happen(client, change, status: int, code: str) -> None:
    response = await client.post("/api/appointments", json=VISIT | change)
    assert (response.status_code, response.json()["code"]) == (status, code)


async def slots(client, day: str):
    params = {"propertyId": "prop_010", "date": day}
    return (await client.get("/api/appointments/available-slots", params=params)).json()["data"]


async def test_the_calendar_shows_what_is_free(client) -> None:
    await client.post("/api/appointments", json=VISIT)
    day = await slots(client, "2026-12-29")
    free = {slot["time"]: slot["available"] for slot in day["slots"]}
    assert free["10:00"] is False
    assert free["11:00"] is True
    assert day["timezone"] == "America/New_York"


async def test_a_closed_day_says_why_and_offers_others(client) -> None:
    sunday = await slots(client, "2026-12-27")
    assert sunday["slots"] == []
    assert sunday["closedCode"] == "closed"
    days = sunday["nextOpenDays"]
    assert (days[0], days[-1]) == ("2026-12-28", "2027-02-23"), "until the calendar ends"


async def test_a_visit_cannot_be_guessed(client) -> None:
    response = await client.get("/api/appointments/1")
    assert response.status_code == 404
    assert (await client.delete("/api/appointments/1")).status_code == 404
