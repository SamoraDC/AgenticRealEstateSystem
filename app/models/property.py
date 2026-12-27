"""Rental listings and the criteria used to search for them."""

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BeforeValidator, Field, model_validator

from .base import ApiModel

PropertyType = Literal[
    "Apartment",
    "Condo",
    "House",
    "Townhouse",
    "Studio",
    "Loft",
    "Penthouse",
    "Multi-Family",
    "Manufactured",
]

Amenity = Literal[
    "a/c",
    "bbq_area",
    "beach_access",
    "business_center",
    "children_playground",
    "concierge",
    "doorman",
    "ev_charging",
    "gym",
    "laundry",
    "ocean_view",
    "parking",
    "pet_spa",
    "pool",
    "private_dock",
    "rooftop",
    "smart_home",
    "spa",
    "storage_unit",
    "tennis_court",
    "valet",
    "wine_cellar",
]

Pet = Literal["dog", "cat"]
Number = int | float

_TYPE_NAMES = {
    "apartment": "Apartment",
    "condo": "Condo",
    "condominium": "Condo",
    "house": "House",
    "single family": "House",
    "single-family": "House",
    "townhouse": "Townhouse",
    "studio": "Studio",
    "loft": "Loft",
    "penthouse": "Penthouse",
    "multi-family": "Multi-Family",
    "multi family": "Multi-Family",
    "manufactured": "Manufactured",
}


def normalise_type(value: Any) -> Any:
    """Map the names used by each data source to the ones shown in the interface."""
    if isinstance(value, str):
        return _TYPE_NAMES.get(value.strip().lower(), value.strip()) or None
    return value


class Contact(ApiModel):
    """Whoever published the listing."""

    name: str | None = None
    phone: str | None = None
    email: str | None = None
    website: str | None = None


class Property(ApiModel):
    """A rental listing. ``None`` always means "the listing does not say"."""

    id: str
    formatted_address: str
    address_line1: str
    address_line2: str | None = None
    city: str
    state: str
    zip_code: str | None = None
    county: str | None = None
    latitude: float | None = None
    longitude: float | None = None

    property_type: Annotated[str | None, BeforeValidator(normalise_type)] = None
    price: Number | None = Field(None, description="Monthly rent in US dollars")
    bedrooms: Number | None = Field(None, description="Zero for a studio")
    bathrooms: Number | None = None
    square_footage: Number | None = None
    lot_size: Number | None = None
    year_built: int | None = None

    status: str = "Active"
    listed_date: date | None = None
    days_on_market: int | None = None
    available_from: date | None = None
    lease_months: int | None = None
    mls_name: str | None = None
    mls_number: str | None = None
    listing_agent: Contact | None = None
    listing_office: Contact | None = None

    description: str | None = None
    amenities: list[str] | None = None
    pet_policy: str | None = None
    utilities_included: list[str] | None = None

    source: Literal["catalogue", "rentcast"] = "catalogue"


class SearchCriteria(ApiModel):
    """Filters of a search. Empty criteria match every listing."""

    city: str | None = Field(None, max_length=120)
    state: str | None = Field(None, max_length=20)
    min_price: Number | None = Field(None, ge=0)
    max_price: Number | None = Field(None, ge=0)
    min_bedrooms: Number | None = Field(None, ge=0)
    max_bedrooms: Number | None = Field(None, ge=0)
    min_bathrooms: Number | None = Field(None, ge=0)
    max_bathrooms: Number | None = Field(None, ge=0)
    min_square_footage: Number | None = Field(None, ge=0)
    max_square_footage: Number | None = Field(None, ge=0)
    property_type: Annotated[PropertyType | None, BeforeValidator(normalise_type)] = None
    amenities: list[Amenity] = Field(default_factory=list)
    pets: Pet | None = None

    @model_validator(mode="after")
    def _check_ranges(self) -> "SearchCriteria":
        for name in ("price", "bedrooms", "bathrooms", "square_footage"):
            low, high = getattr(self, f"min_{name}"), getattr(self, f"max_{name}")
            if low is not None and high is not None and low > high:
                raise ValueError(f"the minimum {name} is greater than the maximum")
        return self

    @property
    def property_types(self) -> tuple[str, ...]:
        """Return the types that satisfy the filter. To who rents it, a condo is an apartment."""
        if self.property_type == "Apartment":
            return "Apartment", "Condo"
        return (self.property_type,) if self.property_type else ()

    def active(self) -> dict[str, Any]:
        """Return only the filters that are in use."""
        return {key: value for key, value in self.model_dump().items() if value not in (None, [])}
