"""Search of listings, built on the filters the customer already gave."""

import math
from dataclasses import dataclass, field
from typing import Any, Literal, get_args

from pydantic import BaseModel, Field

from app.agents.deps import AgentDeps
from app.data.locations import areas_for, split_places
from app.data.source import SortOrder, in_order, unverified_filters
from app.models import Amenity, Property, PropertyType, SearchCriteria
from app.models.property import Pet
from app.nlu import fully_read, parse_search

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
    property_type: PropertyType | None = Field(None, description='"Apartment" also finds condos')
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
        None,
        description="Preferences that no other field covers, in a few words each. Never a place, "
        "a rent or a number of rooms",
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
    closest_rent: float | None = None
    known_areas: tuple[str, ...] = ()

    @property
    def last_number(self) -> int:
        """Return the number of the last listing shown."""
        return self.first_number + len(self.listings) - 1

    def by_evidence(self) -> tuple[SearchCriteria, SearchCriteria]:
        """Separate the filters that were applied from those the source has no data for."""
        missing = set(self.not_checked)
        applied = self.criteria.model_dump(exclude=missing)
        return SearchCriteria(**applied), SearchCriteria(
            **self.criteria.model_dump(include=missing)
        )


def correct(
    current: SearchCriteria, request: SearchRequest, message: str
) -> tuple[SearchRequest, SearchCriteria]:
    """Make the request of the model agree with the message, and return apart what changed.

    Free models forget the budget, read "up to 1,500" as a minimum or send "2 bedrooms" as a wish.
    The rules correct them only when they understand every word of the message. In "I make 8,000 a
    month and work in Brickell" the model knows better.
    """
    if request.more:
        return request, SearchCriteria()
    wishes = request.wishes or []
    sent = request.model_dump(include=set(SearchCriteria.model_fields), exclude_none=True)
    in_use = {} if request.start_over else current.active()
    stated = parse_search(message) if fully_read(message) else {}
    if "amenities" in stated:
        stated["amenities"] = list(dict.fromkeys(in_use.get("amenities", []) + stated["amenities"]))
    wished: dict[str, Any] = {}
    for wish in filter(fully_read, wishes):
        wished |= parse_search(wish)

    fixed: dict[str, Any] = {}
    for name, fields in _FIELDS.items():
        said, hinted, chosen, kept = (
            {key: values[key] for key in fields if key in values}
            for values in (stated, wished, sent, in_use)
        )
        if name in request.remove:
            continue
        if said and not _same(name, said, chosen or kept):
            fixed |= dict.fromkeys(chosen) | said
        elif not said and not chosen and hinted != kept and name not in ("amenities", "pets"):
            fixed |= hinted  # a number of rooms is never just a wish, but a pool may be
    if area := _named_area(request.city, [message, *wishes]):
        fixed["city"] = area
    filters = {key: value for key, value in (sent | fixed).items() if value is not None}
    wishes = [wish for wish in wishes if not _repeats(wish, filters)]
    changed = SearchCriteria(**{key: value for key, value in fixed.items() if value is not None})
    return request.model_copy(update=fixed | {"wishes": wishes or None}), changed


def _areas(city: str | None) -> set[str]:
    return set().union(*map(areas_for, split_places(city or "")))


def _same(name: FilterName, said: dict[str, Any], other: dict[str, Any]) -> bool:
    if name == "place":  # "Austin" and "Austin, TX" are one place that the catalog does not know
        known = _areas(said["city"])
        return "city" in other and (not known or known == _areas(other["city"]))
    if name == "amenities":
        return set(said["amenities"]) == set(other.get("amenities", []))
    return said == other


def _named_area(city: str | None, texts: list[str]) -> str | None:
    """Return the area that was named, when the model sent only the city around it."""
    around = _areas(city)
    named = [str(parse_search(text).get("city") or "") for text in texts]
    if any(_areas(place) >= around for place in named):  # the city was named as well
        return None
    return next((place for place in named if _areas(place) and _areas(place) < around), None)


def _repeats(wish: str, filters: dict[str, Any]) -> bool:
    """Tell whether a wish such as "2 bedrooms" says nothing that the filters do not."""
    found = parse_search(wish) if fully_read(wish) else {}
    return bool(found) and all(filters.get(key) == value for key, value in found.items())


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


async def run_search(deps: AgentDeps, request: SearchRequest) -> SearchReport:
    """Search, and save filters and results in the shared state."""
    state = deps.state
    criteria = state.criteria if request.more else merge(state.criteria, request)
    order = state.order if request.more else (request.order or state.order)
    found = in_order(await deps.source.search(criteria), order)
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
            await _drop_each_filter(deps, report)
    return report


async def _drop_each_filter(deps: AgentDeps, report: SearchReport) -> None:
    """Say which filter is in the way, and how far the rent is, so that nobody has to guess."""
    criteria, active = report.criteria, report.criteria.active()
    for name in FILTER_NAMES:
        if not active.keys() & set(_FIELDS[name]):
            continue
        looser = {key: value for key, value in active.items() if key not in _FIELDS[name]}
        found = await deps.source.search(SearchCriteria(**looser))
        if found:
            report.without_filter[name] = len(found)
        if name == "price":
            low, high = criteria.min_price or 0, criteria.max_price or math.inf
            rents = [home.price for home in found if home.price is not None]
            report.closest_rent = min(
                rents, key=lambda rent: max(low - rent, rent - high), default=None
            )
