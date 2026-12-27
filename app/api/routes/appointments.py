"""Requests to visit a property."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.models import Appointment, AppointmentRequest, Property
from app.orchestration.service import ListingNotFound
from config.settings import DataMode

from ..deps import App, limited
from ..schemas import ApiResponse, DaySlots

router = APIRouter(prefix="/api/appointments", tags=["visits"])


async def _listing(app: App, property_id: str, mode: DataMode) -> Property:
    listing = await app.chat.source(mode).get(property_id)
    if listing is None:
        raise ListingNotFound
    return listing


@router.get("/available-slots")
async def available_slots(
    app: App,
    property_id: Annotated[str, Query(alias="propertyId")],
    day: Annotated[date, Query(alias="date")],
    mode: DataMode = "mock",
) -> ApiResponse[DaySlots]:
    """Return the hours of a day, in the time zone of the property, and the days with free ones."""
    listing = await _listing(app, property_id, mode)
    closed = app.visits.why_closed(listing, day)
    return ApiResponse(
        data=DaySlots(
            slots=app.visits.slots(listing, day),
            timezone=str(app.visits.zone(listing)),
            closed_code=closed.code if closed else None,
            closed_reason=str(closed) if closed else None,
            next_open_days=[str(open_day) for open_day in app.visits.next_open_days(listing)],
        )
    )


@router.post("", status_code=201, dependencies=[limited])
async def request_visit(
    app: App, request: AppointmentRequest, mode: DataMode = "mock"
) -> ApiResponse[Appointment]:
    """Save a request. It stays pending until the listing office confirms it."""
    visit = app.visits.book(await _listing(app, request.property_id, mode), request)
    if request.session_id:
        await app.chat.visit_requested(request.session_id, visit)
    return ApiResponse(data=visit)


@router.get("/{visit_id}")
async def read_visit(app: App, visit_id: str) -> ApiResponse[Appointment]:
    """Return a visit to whoever has its id, which cannot be guessed."""
    return ApiResponse(data=_existing(app.visits.get(visit_id)))


@router.delete("/{visit_id}")
async def cancel_visit(app: App, visit_id: str) -> ApiResponse[Appointment]:
    """Cancel a visit and free its hour."""
    return ApiResponse(data=_existing(app.visits.cancel(visit_id)))


def _existing(visit: Appointment | None) -> Appointment:
    if visit is None:
        raise HTTPException(404, "This visit does not exist.")
    return visit
