"""Search of listings, built on the filters the customer already gave."""

from dataclasses import dataclass, field
from datetime import date
from typing import Literal, get_args

from pydantic import BaseModel, Field

from app.agents.deps import AgentDeps
from app.data.locations import areas_for, split_places
from app.data.source import unverified_filters
from app.models import Amenity, Property, PropertyType, SearchCriteria
from app.models.property import Pet
from app.orchestration.state import SortOrder

PAGE = 5
MAX_WISHES = 6

FilterName = Literal[
    "place", "price", "bedrooms", "bathrooms", "size", "property_type", "amenities", "pets"
]
FILTER_NAMES: tuple[FilterName, ...] = get_args(FilterName)
_FIELDS: dict[FilterName, tuple[str, ...]] = {
    "place": ("city", "state"),
    "price": ("min_price", "max_price"),
    "bedrooms": ("min_bedrooms", "max_bedrooms"),
    "bathrooms": ("min_bathrooms", "max_bathrooms"),
    "size": ("min_square_footage", "max_square_footage"),
    "property_type": ("property_type",),
    "amenities": ("amenities",),
    "pets": ("pets",),
}


class SearchRequest(BaseModel):
    """What changes in the search. Filters left out keep their current value."""

    city: str | None = Field(
        None, description="City or neighborhood as the customer said it. Separate several by commas"
    )
    state: str | None = Field(None, description="Two-letter US state, only if the customer said it")
    min_price: int | None = Field(None, description="Monthly rent in US dollars")
    max_price: int | None = Field(None, description="Monthly rent in US dollars")
    min_bedrooms: int | None = Field(
        None, description='For "2 bedrooms" set the minimum and the maximum to 2'
    )
    max_bedrooms: int | None = None
    min_bathrooms: float | None = None
    min_square_footage: int | None = None
    max_square_footage: int | None = None
    property_type: PropertyType | None = None
    amenities: list[Amenity] | None = Field(
        None, description="Only what the customer cannot live without. Replaces the current list"
    )
    pets: Pet | None = Field(None, description="The pet that will live there")
    order: SortOrder | None = None
    more: bool = Field(False, description="Show the next results of the current search")
    remove: list[FilterName] = Field(
        default_factory=list, description="Filters the customer gave up on"
    )
    start_over: bool = Field(False, description="Forget all current filters first")
    wishes: list[str] | None = Field(
        None, description="Preferences no filter covers, in a few words each"
    )


@dataclass
class SearchReport:
    """What a search found, for whoever writes the answer."""

    criteria: SearchCriteria
    total: int
    listings: list[Property]
    first_number: int
    order: SortOrder
    more_asked: bool = False
    not_checked: list[str] = field(default_factory=list)
    without_filter: dict[FilterName, int] = field(default_factory=dict)
    known_areas: tuple[str, ...] = ()

    @property
    def last_number(self) -> int:
        """Return the number of the last listing shown."""
        return self.first_number + len(self.listings) - 1


def merge(current: SearchCriteria, request: SearchRequest) -> SearchCriteria:
    """Apply a request on top of the current filters, or raise ``ValueError``."""
    values = {} if request.start_over else current.active()
    for name in request.remove:
        for key in _FIELDS[name]:
            values.pop(key, None)
    changes = request.model_dump(include=set(SearchCriteria.model_fields), exclude_none=True)

    if "city" in changes and "state" not in changes:
        values.pop("state", None)
    if changes.keys() & set(_FIELDS["bedrooms"]):
        # "At least 1 bedroom" after "2 bedrooms" must not become "1 to 2".
        for key in _FIELDS["bedrooms"]:
            values.pop(key, None)
        if values.get("property_type") == "Studio" and "property_type" not in changes:
            values.pop("property_type")
    elif changes.get("property_type") == "Studio":
        for key in _FIELDS["bedrooms"]:
            values.pop(key, None)
    for low, high in (_FIELDS["price"], _FIELDS["size"]):
        # "Up to 2,000" after "from 3,000" replaces it, instead of asking for the impossible.
        if low in changes and high not in changes and values.get(high, changes[low]) < changes[low]:
            values.pop(high)
        if (
            high in changes
            and low not in changes
            and values.get(low, changes[high]) > changes[high]
        ):
            values.pop(low)
    return SearchCriteria(**(values | changes))


def _sorted(listings: list[Property], order: SortOrder) -> list[Property]:
    if order == "largest":
        return sorted(listings, key=lambda p: -(p.square_footage or 0))
    if order == "newest":
        return sorted(listings, key=lambda p: p.listed_date or date.min, reverse=True)
    return listings  # sources already answer cheapest first


async def run_search(deps: AgentDeps, request: SearchRequest) -> SearchReport:
    """Search, and save filters and results in the shared state."""
    state = deps.state
    criteria = state.criteria if request.more else merge(state.criteria, request)
    order = state.order if request.more else (request.order or state.order)
    found = _sorted(await deps.source.search(criteria), order)
    shown_before = len(state.result_ids) if request.more else 0
    page = found[shown_before : shown_before + PAGE]

    if request.start_over:
        state.wishes = []
    if request.wishes:
        wishes = [wish.strip()[:80] for wish in request.wishes if wish.strip()]
        state.wishes = list(dict.fromkeys([*state.wishes, *wishes]))[-MAX_WISHES:]
    state.criteria, state.order, state.total_found = criteria, order, len(found)
    if page:
        # With nothing found, the listings already on screen stay valid.
        state.result_ids = [*state.result_ids[:shown_before], *(p.id for p in page)]
        deps.results |= {p.id: p for p in page}
        deps.shown = list(range(shown_before + 1, shown_before + len(page) + 1))
        if not request.more:
            state.selected_id, state.visit_draft = None, None
            deps.listing, deps.similar = None, []

    report = SearchReport(
        criteria=criteria,
        total=len(found),
        listings=page,
        first_number=shown_before + 1,
        order=order,
        more_asked=request.more,
        not_checked=unverified_filters(page, criteria),
    )
    if not found:
        places = split_places(criteria.city or "")
        if deps.source.areas and places and not any(areas_for(place) for place in places):
            report.known_areas = deps.source.areas
        elif not deps.source.costs_quota:
            report.without_filter = await _count_without_each_filter(deps, criteria)
    return report


async def _count_without_each_filter(
    deps: AgentDeps, criteria: SearchCriteria
) -> dict[FilterName, int]:
    """Say which filter is in the way, so that nobody has to guess."""
    active, counts = criteria.active(), {}
    for name in FILTER_NAMES:
        if active.keys() & set(_FIELDS[name]):
            looser = {key: value for key, value in active.items() if key not in _FIELDS[name]}
            if count := len(await deps.source.search(SearchCriteria(**looser))):
                counts[name] = count
    return counts
