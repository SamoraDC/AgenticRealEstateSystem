"""Alex without a model: reads the filters with rules and reports what was found."""

import re
from collections.abc import Sequence

from app.agents.base import Outcome
from app.agents.deps import AgentDeps
from app.data import DataSourceUnavailable, UnsupportedSearch
from app.data.source import SortOrder
from app.models import Property, SearchCriteria
from app.nlu import parse_search, plain, read_intent
from app.nlu.search_terms import AMENITY_WORDS
from app.texts.formats import TYPES, amenity, area, join, money, name
from app.tools import (
    CannotHandOver,
    FilterName,
    SearchReport,
    SearchRequest,
    hand_over,
    run_search,
)

_MORE = re.compile(
    r"\b(?:(?:more|other) (?:options|listings|homes|houses|apartments|condos|studios|places)|"
    r"show (?:me )?(?:more|others)|(?:anything|what) else|next (?:ones|page|results))\b"
)
_CHEAPER = re.compile(r"\b(?:cheaper|less expensive)\b")
_SIMILAR = re.compile(r"\b(?:similar|like (?:this|it|that))\b")
_YES = re.compile(r"(?:yes|yeah|yep|sure|please|ok|okay|[\s,.!])+")
_ORDERS: list[tuple[re.Pattern[str], SortOrder]] = [
    (re.compile(r"\b(?:largest|biggest)\b"), "largest"),
    (re.compile(r"\b(?:newest|latest|most recent)\b"), "newest"),
    # "The cheapest" asks for an order. "Cheaper" asks for less than what is on screen.
    (re.compile(r"\b(?:cheapest|least expensive)\b"), "cheapest"),
]
_START_OVER = re.compile(r"\b(?:start over|new search|from scratch)\b")
_GIVEN_UP = re.compile(r"\b(?:remove|drop|forget|skip|without|(?:do|does)n'?t need)\b[^,.;]*")
_ANY = r"\b(?:any|no|whatever)\s+(?:the )?"
_DROP: list[tuple[re.Pattern[str], FilterName]] = [
    (re.compile(_ANY + r"(?:price|budget|rent)\b"), "price"),
    (re.compile(_ANY + r"(?:area|neighborhood|place|location)\b"), "place"),
    (re.compile(_ANY + r"type\b"), "property_type"),
]

_FILTERS: dict[FilterName, str] = {
    "place": "the area",
    "price": "the price limit",
    "bedrooms": "the number of bedrooms",
    "bathrooms": "the number of bathrooms",
    "size": "the size",
    "property_type": "the type of home",
    "amenities": "the amenities",
    "pets": "the pet requirement",
}
_PETS = {"dog": "dogs", "cat": "cats"}

_HELP = (
    "I can search by area, rent, bedrooms, type, amenities and pets. For example: 2 bedrooms in "
    "Brickell up to $6,000 with a pool."
)
_CHOOSE_FIRST = (
    "To visit a home we need to choose one first. Which area and price do you have in mind?"
)
_UNAVAILABLE = "Live listings are not available right now. Please try again later."
_UNSUPPORTED = (
    "I search live listings in one city at a time, with its state, as in Austin, TX. They have no "
    "separate type for lofts and penthouses."
)
_CONTRADICTION = "The minimum is higher than the maximum. What are the two values?"


def _rooms(low: float | None, high: float | None, noun: str) -> str:
    """Write "2 bedrooms", "2 to 3 bedrooms", "3 or more bedrooms" or "up to 2 bedrooms"."""
    if low is not None and low == high:
        return f"{low:g} {noun}{'' if low == 1 else 's'}"
    if not low:
        return f"up to {high:g} {noun}s"
    return f"{low:g} or more {noun}s" if high is None else f"{low:g} to {high:g} {noun}s"


def _homes(criteria: SearchCriteria, count: int) -> str:
    """Return "1 studio", "3 condos" or "no options"."""
    kind = name(TYPES, criteria.property_type) if criteria.property_type else "option"
    return f"{count or 'no'} {kind}{'' if count == 1 else 's'}"


def describe_filters(criteria: SearchCriteria) -> str:
    """Return the filters as the end of a sentence, such as " in Brickell, with 2 bedrooms".

    The type is the only one left out, because the sentence already says "3 condos".
    """
    found = []
    if criteria.city:
        found.append(f"in {criteria.city}")
    for low, high, noun in (
        (criteria.min_bedrooms, criteria.max_bedrooms, "bedroom"),
        (criteria.min_bathrooms, criteria.max_bathrooms, "bathroom"),
    ):
        if low or high:
            found.append(f"with {_rooms(low, high, noun)}")
    for low, high, written in (
        (criteria.min_price, criteria.max_price, money),
        (criteria.min_square_footage, criteria.max_square_footage, area),
    ):
        if low is not None:
            found.append(f"from {written(low)}")
        if high is not None:
            found.append(f"up to {written(high)}")
    if criteria.amenities:
        found.append(f"with {join([amenity(code) for code in criteria.amenities])}")
    if criteria.pets:
        found.append(f"allowing {_PETS[criteria.pets]}")
    return f" {', '.join(found)}" if found else ""


def _nothing(report: SearchReport, found: str) -> str:
    """Say which filter is in the way, so that the customer knows what to change."""
    if report.known_areas:
        return f"{found}. This catalog only covers {join(report.known_areas)}."
    if not report.without_filter:
        return f"{found}. Changing a single filter is not enough. Shall we loosen two of them?"
    best = sorted(report.without_filter.items(), key=lambda item: -item[1])[:2]
    sentences = [
        f"{found}.",
        *(f"Without {_FILTERS[key]} I find {count}." for key, count in best),
    ]
    if report.closest_rent:
        sentences.append(f"The rent closest to the limit is {money(report.closest_rent)}.")
    return " ".join([*sentences, "Would you like to change that?"])


def _rents(homes: list[Property]) -> str:
    """Return "$4,950 a month" or "$4,950 to $5,750 a month", or nothing when no home has one."""
    rents = [home.price for home in homes if home.price is not None]
    if not rents:
        return ""
    low, high = money(min(rents)), money(max(rents))
    return f"{low} a month" if low == high else f"{low} to {high} a month"


def _describe(report: SearchReport) -> str:
    applied, unchecked = report.by_evidence()
    found = f"I found {_homes(applied, report.total)}{describe_filters(applied)}"
    if report.total == 0:
        return _nothing(report, found)
    if not report.listings:
        return (
            f"You have already seen all {report.total} options with these filters. Would you like "
            "to change one of them?"
        )
    rents = _rents(report.listings)
    if report.more_asked:
        text = (
            f"Here are options {report.first_number} to {report.last_number} of {report.total}. "
            "Which one would you like to know more about?"
        )
    elif report.total == 1:
        text = f"{found}{rents and f', for {rents}'}. Would you like to know more about it?"
    else:
        below = rents and f" The ones below rent for {rents}."
        text = f"{found}.{below} Which one would you like to know more about?"
    if not report.not_checked:
        return text
    items = [amenity(code) for code in unchecked.amenities]
    items += [_PETS[unchecked.pets]] if unchecked.pets else []
    return (
        f"{text} The source says nothing about {join(items, 'or')}, so check that with the "
        "listing office."
    )


def _amenities(text: str, asked: list[str], current: Sequence[str]) -> list[str]:
    """Add what the customer asks for to the current list, and take out what they gave up."""
    given_up = " ".join(_GIVEN_UP.findall(text))
    refused = {code for words, code in AMENITY_WORDS if re.search(rf"\b(?:{words})\b", given_up)}
    return [code for code in dict.fromkeys([*current, *asked]) if code not in refused]


def _read(deps: AgentDeps) -> SearchRequest | None:
    """Turn the message into a search, or return None when it is about something else."""
    text, state, listing = plain(deps.message), deps.state, deps.listing
    found, start_over = parse_search(deps.message), bool(_START_OVER.search(text))
    current = [] if start_over else list(state.criteria.amenities)
    wanted = _amenities(text, found.get("amenities", []), current)
    if "amenities" in found or wanted != current:
        found["amenities"] = wanted
    remove = [filter_name for pattern, filter_name in _DROP if pattern.search(text)]
    order = next((order for pattern, order in _ORDERS if pattern.search(text)), None)
    cheaper = _CHEAPER.search(text) and "max_price" not in found
    if cheaper:
        prices = [p.price for p in deps.results.values() if p.price]
        if reference := (listing.price if listing else min(prices, default=None)):
            found["max_price"] = int(reference) - 1
    if listing and (_SIMILAR.search(text) or (cheaper and not state.criteria.active())):
        found = {"city": listing.city, "state": listing.state} | found
        if listing.bedrooms is not None:
            rooms = int(listing.bedrooms)
            found = {"min_bedrooms": rooms, "max_bedrooms": rooms} | found
    if found or remove or order:
        return SearchRequest(**found, remove=remove, order=order, start_over=start_over)
    if _MORE.search(text) and state.result_ids:
        return SearchRequest(more=True)
    return None


def _accept(deps: AgentDeps) -> Outcome:
    """Answer "yes" to "which one would you like to know more about?"."""
    count = len(deps.state.result_ids)
    if count == 1:
        try:
            return hand_over(deps, "property_agent", "wants to know more about the result", 1)
        except CannotHandOver:
            pass
    return f"Which one? Tell me its number, from 1 to {count}." if count else _HELP


async def answer_search(deps: AgentDeps) -> Outcome:
    """Search what the message asks for, or explain what can be asked."""
    if deps.state.total_found and _YES.fullmatch(plain(deps.message)):
        return _accept(deps)
    request = _read(deps)
    if request is None:
        return _CHOOSE_FIRST if read_intent(deps.message) == "visit" else _HELP
    arguments = request.model_dump(mode="json", exclude_defaults=True)
    with deps.trace.tool(deps.agent, "search_properties", arguments) as call:
        try:
            report = await run_search(deps, request)
        except (DataSourceUnavailable, UnsupportedSearch) as error:
            call.result = str(error)
            return _UNAVAILABLE if isinstance(error, DataSourceUnavailable) else _UNSUPPORTED
        except ValueError:
            call.result = "invalid filters"
            return _CONTRADICTION
        call.result = f"{report.total} found, {len(report.listings)} shown"
    return _describe(report)
