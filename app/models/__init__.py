"""Domain models shared by the API, the agents and the data layer."""

from .appointment import Appointment, AppointmentRequest, TimeSlot
from .property import Amenity, Property, PropertyType, SearchCriteria

__all__ = [
    "Amenity",
    "Appointment",
    "AppointmentRequest",
    "Property",
    "PropertyType",
    "SearchCriteria",
    "TimeSlot",
]
