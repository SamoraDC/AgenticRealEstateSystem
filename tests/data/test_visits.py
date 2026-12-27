"""Visits: business hours of the property, notice, holidays and one visit per hour."""

from datetime import date, datetime, time, timedelta

import pytest

from app.data import Database, LocalCatalog, VisitBook, VisitProblem
from app.data.visits import us_holidays
from app.models import AppointmentRequest
from tests.support import NOW, settings

MONDAY = date(2026, 12, 28)


@pytest.fixture
async def listing():
    return await LocalCatalog().get("prop_001")


@pytest.fixture
def clock() -> list[datetime]:
    return [NOW]


@pytest.fixture
def book(clock) -> VisitBook:
    return VisitBook(settings(), Database(":memory:"), clock=lambda: clock[0])


def request(day: date = MONDAY, at: str = "10:00", **values) -> AppointmentRequest:
    return AppointmentRequest(
        **{
            "property_id": "prop_001",
            "client_name": "Jane Smith",
            "client_email": "jane@example.com",
            "client_phone": "+1 305 555 0100",
            "preferred_date": day,
            "preferred_time": at,
        }
        | values
    )


@pytest.mark.parametrize(
    ("day", "at", "code"),
    [
        (date(2020, 2, 28), time(10), "past"),
        (date(2026, 12, 26), time(10), "closed"),  # Saturday
        (date(2026, 12, 27), time(10), "closed"),  # Sunday
        (date(2027, 1, 1), time(10), "closed"),  # New Year's Day
        (date(2027, 6, 1), time(10), "too_far"),
        (MONDAY, time(3), "not_offered"),
        (MONDAY, time(10, 30), "not_offered"),
        (MONDAY, time(18), "not_offered"),
    ],
)
def test_refuses_impossible_hours(book, listing, day: date, at: time, code: str) -> None:
    with pytest.raises(VisitProblem) as problem:
        book.check(listing, day, at)
    assert problem.value.code == code


def test_asks_for_notice(book, listing, clock) -> None:
    clock[0] = NOW + timedelta(days=2, hours=17, minutes=30)  # Monday, 08:30 in Miami
    assert book.now(listing).hour == 8
    with pytest.raises(VisitProblem) as problem:
        book.check(listing, MONDAY, time(10))
    assert problem.value.code == "too_soon"
    free = [slot.time for slot in book.slots(listing, MONDAY) if slot.available]
    assert free[0] == "11:00"


def test_an_hour_belongs_to_one_visit(book, listing) -> None:
    visit = book.book(listing, request())
    assert visit.status == "pending"
    assert visit.timezone == "America/New_York"
    with pytest.raises(VisitProblem) as problem:
        book.book(listing, request(client_name="Another Person"))
    assert problem.value.code == "taken"
    assert str(problem.value) == "10:00 AM on Monday, December 28 is already taken."
    book.cancel(visit.id)
    assert book.book(listing, request()).id != visit.id


async def test_other_listings_keep_the_same_hour_free(book, listing) -> None:
    book.book(listing, request())
    other = await LocalCatalog().get("prop_002")
    assert book.book(other, request(property_id="prop_002")).status == "pending"


def test_the_id_is_a_secret(book, listing) -> None:
    visit = book.book(listing, request())
    assert len(visit.id) >= 20
    assert book.get(visit.id) == visit
    assert book.get("1") is None
    assert book.cancel("1") is None


def test_next_open_days_skip_weekend_and_holiday(book, listing) -> None:
    days = book.next_open_days(listing, 5)
    assert [str(day) for day in days] == [
        "2026-12-28",
        "2026-12-29",
        "2026-12-30",
        "2026-12-31",
        "2027-01-04",
    ]


def test_holidays_on_a_weekend_move_to_a_weekday() -> None:
    assert us_holidays(2026)[date(2026, 7, 3)] == "Independence Day"
    assert us_holidays(2027)[date(2027, 12, 31)] == "New Year's Day"


@pytest.mark.parametrize(
    "values",
    [
        {"client_email": "jane@"},
        {"client_phone": "call me"},
        {"client_name": " "},
        {"preferred_date": "2026-02-31"},
        {"preferred_time": "25:00"},
        {"message": "x" * 1001},
    ],
)
def test_the_form_is_validated(values: dict) -> None:
    with pytest.raises(ValueError):
        request(**values)
