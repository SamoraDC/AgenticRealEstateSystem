"""Visits to a property."""

import re
from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, StringConstraints

from .base import ApiModel

AppointmentStatus = Literal["pending", "confirmed", "cancelled", "completed"]
AppointmentType = Literal["viewing", "consultation", "negotiation"]

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


def _check_email(value: str) -> str:
    if not _EMAIL.match(value):
        raise ValueError("invalid email address")
    return value


def _check_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if not 7 <= len(digits) <= 15 or re.search(r"[^\d\s().+-]", value):
        raise ValueError("invalid phone number")
    return value


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
Email = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=254), AfterValidator(_check_email)
]
Phone = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=40), AfterValidator(_check_phone)
]


class TimeSlot(ApiModel):
    """One hour of the visit calendar of a property."""

    id: str
    time: str
    available: bool


class AppointmentRequest(ApiModel):
    """What the booking form sends."""

    property_id: str = Field(min_length=1, max_length=200)
    client_name: Name
    client_email: Email
    client_phone: Phone
    preferred_date: date
    preferred_time: time
    message: str | None = Field(None, max_length=1000)
    appointment_type: AppointmentType = "viewing"
    session_id: str | None = Field(
        None, max_length=64, description="Conversation where the visit was prepared"
    )


class Appointment(ApiModel):
    """A visit request. It stays pending until the listing office confirms it."""

    id: str
    property_id: str
    property_address: str
    client_name: str
    client_email: str
    client_phone: str
    scheduled_date: date
    scheduled_time: str
    timezone: str
    duration_minutes: int
    status: AppointmentStatus = "pending"
    appointment_type: AppointmentType = "viewing"
    message: str | None = None
    created_at: datetime
    updated_at: datetime
