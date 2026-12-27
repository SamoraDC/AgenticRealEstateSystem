"""Visit calendar: which hours exist, which are free, and the requests already made."""

import secrets
import sqlite3
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from app.models import Appointment, AppointmentRequest, Property, TimeSlot
from app.texts import formats
from config import Settings

from .database import Database
from .locations import timezone_for

ProblemCode = Literal["closed", "past", "too_soon", "too_far", "not_offered", "taken"]


class VisitProblem(Exception):
    """A visit cannot happen at that moment. The message is safe to show to the customer."""

    def __init__(self, code: ProblemCode, message: str) -> None:
        super().__init__(message)
        self.code = code


def us_holidays(year: int) -> dict[date, str]:
    """Return the federal holidays of a year, moved to a weekday when they fall on a weekend."""

    def nth(month: int, weekday: int, position: int) -> date:
        first = date(year, month, 1)
        return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (position - 1))

    def observed(day: date) -> date:
        return day + timedelta(days={5: -1, 6: 1}.get(day.weekday(), 0))

    memorial_day = nth(5, 0, 5) if nth(5, 0, 5).month == 5 else nth(5, 0, 4)
    return {
        observed(date(year, 1, 1)): "New Year's Day",
        nth(1, 0, 3): "Martin Luther King Jr. Day",
        nth(2, 0, 3): "Presidents' Day",
        memorial_day: "Memorial Day",
        observed(date(year, 6, 19)): "Juneteenth",
        observed(date(year, 7, 4)): "Independence Day",
        nth(9, 0, 1): "Labor Day",
        nth(10, 0, 2): "Columbus Day",
        observed(date(year, 11, 11)): "Veterans Day",
        nth(11, 3, 4): "Thanksgiving Day",
        observed(date(year, 12, 25)): "Christmas Day",
        observed(date(year + 1, 1, 1)): "New Year's Day",
    }


class VisitBook:
    """Business hours in the time zone of the property, and the requests stored in SQLite."""

    def __init__(
        self,
        settings: Settings,
        database: Database,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._settings = settings
        self._database = database
        self._clock = clock

    # Calendar

    def zone(self, listing: Property) -> ZoneInfo:
        """Return the time zone where the visit happens."""
        return ZoneInfo(timezone_for(listing.state))

    def now(self, listing: Property) -> datetime:
        """Return the current time where the property is."""
        return self._clock().astimezone(self.zone(listing))

    def local_now(self) -> datetime:
        """Return the current time where most listings are, when none is chosen."""
        return self._clock().astimezone(ZoneInfo(timezone_for(None)))

    def hours(self) -> list[time]:
        """Return the times at which a visit can start."""
        step = timedelta(minutes=self._settings.visit_slot_minutes)
        start = datetime.combine(date.min, self._settings.visit_opens)
        closes = datetime.combine(date.min, self._settings.visit_closes)
        result = []
        while start + step <= closes:
            result.append(start.time())
            start += step
        return result

    def why_closed(self, listing: Property, day: date) -> VisitProblem | None:
        """Return the reason why no visit can happen on a day, or None if the day is open."""
        today = self.now(listing).date()
        last = today + timedelta(days=self._settings.visit_max_days_ahead)
        if day < today:
            return VisitProblem("past", f"{formats.long_date(day)}, {day.year} is in the past.")
        if day > last:
            until = f"{formats.long_date(last)}, {last.year}"
            return VisitProblem("too_far", f"Visits can be booked until {until}.")
        if holiday := us_holidays(day.year).get(day):
            closed = f"There are no visits on {formats.month_day(day)} ({holiday})."
            return VisitProblem("closed", closed)
        if day.weekday() == 6 or (day.weekday() == 5 and not self._settings.visit_on_saturdays):
            return VisitProblem("closed", f"There are no visits on {day:%A}s.")
        return None

    def slots(self, listing: Property, day: date) -> list[TimeSlot]:
        """Return the hours of a day and whether each one is free. A closed day has none."""
        if self.why_closed(listing, day):
            return []
        taken = self._taken(listing)
        return [
            TimeSlot(
                id=f"{listing.id}_{day}_{at:%H%M}",
                time=f"{at:%H:%M}",
                available=self._starts_at(listing, day, at) not in taken
                and self._has_notice(listing, day, at),
            )
            for at in self.hours()
        ]

    def next_open_days(self, listing: Property, count: int | None = None) -> list[date]:
        """Return the next days with at least one free hour, all of them without a count."""
        day = self.now(listing).date()
        last = day + timedelta(days=self._settings.visit_max_days_ahead)
        found: list[date] = []
        while day <= last and (count is None or len(found) < count):
            if any(slot.available for slot in self.slots(listing, day)):
                found.append(day)
            day += timedelta(days=1)
        return found

    def check(self, listing: Property, day: date, at: time) -> None:
        """Raise :class:`VisitProblem` if the hour cannot be booked."""
        if problem := self.why_closed(listing, day):
            raise problem
        at = at.replace(tzinfo=None)
        if at not in self.hours():
            offered = formats.join([formats.clock(hour) for hour in self.hours()])
            raise VisitProblem("not_offered", f"Visits start at {offered}.")
        if not self._has_notice(listing, day, at):
            hours = self._settings.visit_min_notice_hours
            raise VisitProblem("too_soon", f"Visits need at least {hours} hours of notice.")
        if self._starts_at(listing, day, at) in self._taken(listing):
            when = f"{formats.clock(at)} on {formats.long_date(day)}"
            raise VisitProblem("taken", f"{when} is already taken.")

    # Requests

    def book(self, listing: Property, request: AppointmentRequest) -> Appointment:
        """Save a visit request, or raise :class:`VisitProblem`."""
        day, at = request.preferred_date, request.preferred_time.replace(tzinfo=None)
        self.check(listing, day, at)
        created = self._clock()
        visit = Appointment(
            id=secrets.token_urlsafe(16),
            property_id=listing.id,
            property_address=listing.formatted_address,
            client_name=request.client_name,
            client_email=request.client_email,
            client_phone=request.client_phone,
            scheduled_date=day,
            scheduled_time=f"{at:%H:%M}",
            timezone=str(self.zone(listing)),
            duration_minutes=self._settings.visit_slot_minutes,
            appointment_type=request.appointment_type,
            message=request.message or None,
            created_at=created,
            updated_at=created,
        )
        try:
            with self._database.transaction() as db:
                db.execute(
                    "INSERT INTO visits VALUES (?, ?, ?, ?, ?)",
                    (
                        visit.id,
                        listing.id,
                        self._starts_at(listing, day, at),
                        visit.status,
                        visit.model_dump_json(),
                    ),
                )
        except sqlite3.IntegrityError as error:  # someone booked it a moment ago
            when = f"{formats.clock(at)} on {formats.long_date(day)}"
            raise VisitProblem("taken", f"{when} was just taken.") from error
        return visit

    def get(self, visit_id: str) -> Appointment | None:
        """Return a visit. The id is a secret that only whoever booked it has."""
        with self._database.transaction() as db:
            row = db.execute("SELECT payload FROM visits WHERE id = ?", (visit_id,)).fetchone()
        return Appointment.model_validate_json(row["payload"]) if row else None

    def cancel(self, visit_id: str) -> Appointment | None:
        """Cancel a visit and free its hour. Canceling twice is harmless."""
        visit = self.get(visit_id)
        if visit is None or visit.status == "cancelled":
            return visit
        visit = visit.model_copy(update={"status": "cancelled", "updated_at": self._clock()})
        with self._database.transaction() as db:
            db.execute(
                "UPDATE visits SET status = 'cancelled', payload = ? WHERE id = ?",
                (visit.model_dump_json(), visit_id),
            )
        return visit

    # Helpers

    def _starts_at(self, listing: Property, day: date, at: time) -> str:
        local = datetime.combine(day, at, tzinfo=self.zone(listing))
        return local.astimezone(UTC).isoformat()

    def _has_notice(self, listing: Property, day: date, at: time) -> bool:
        local = datetime.combine(day, at, tzinfo=self.zone(listing))
        return local - self._clock() >= timedelta(hours=self._settings.visit_min_notice_hours)

    def _taken(self, listing: Property) -> set[str]:
        with self._database.transaction() as db:
            rows = db.execute(
                "SELECT starts_at FROM visits WHERE property_id = ? AND status != 'cancelled'",
                (listing.id,),
            ).fetchall()
        return {row["starts_at"] for row in rows}
