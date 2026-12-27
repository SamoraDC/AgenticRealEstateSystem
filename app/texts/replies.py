"""Sentences the application writes without a model: welcome, visits, suggestions."""

from datetime import date, time

from app.models import Appointment, Property
from app.orchestration.state import AgentName, ConversationState, VisitDraft

from .formats import TYPES, clock, join, long_date, money, name, short_date


def home(listing: Property) -> str:
    """Return "the apartment at 5466 Indian Creek Dr"."""
    kind = name(TYPES, listing.property_type) if listing.property_type in TYPES else "home"
    return f"the {kind} at {listing.address_line1}"


def welcome(agent: AgentName, listing: Property | None, days: list[date]) -> str:
    """Return the first message of a conversation."""
    if listing is None or agent == "search_agent":
        return (
            "Hi, I'm Alex. Tell me where you want to live, how much you want to pay and how many "
            "bedrooms you need, and I will look for options."
        )
    if agent == "property_agent":
        price = f"for {money(listing.price)} a month" if listing.price else "with no rent stated"
        return f"Hi, I'm Emma. This is {home(listing)}, {price}. What would you like to know?"
    return (
        f"Hi, I'm Mike. Let's find a time for you to visit {home(listing)}. The next available days "
        f"are {join([short_date(day) for day in days])}. Which day and time work for you?"
    )


def visit_ready(draft: VisitDraft, listing: Property) -> str:
    """Tell the customer that the form is waiting to be sent."""
    return (
        f"The form is ready for {long_date(draft.day)} at {clock(draft.at)}, at "
        f"{listing.address_line1}. Check it, fill in your contact details and send the request. "
        "The visit is confirmed only when the listing office replies."
    )


def visit_sent(visit: Appointment) -> str:
    """Tell the customer what happens after the form."""
    hour = clock(time.fromisoformat(visit.scheduled_time))
    return (
        f"Your request was sent: {long_date(visit.scheduled_date)} at {hour}, at "
        f"{visit.property_address.split(',')[0]}. It is waiting for the listing office to "
        "confirm it. You can view or cancel it on the My visits page."
    )


_START = [
    "2 bedrooms in Brickell up to $6,000",
    "Studios in Wynwood",
    "Houses in Coral Gables with a pool",
]
_ABOUT_LISTING = ["Is the rent fair?", "Are pets allowed?", "I want to schedule a visit"]
_AFTER_REQUEST = ["When is my visit?", "Show me other listings"]


def suggestions(
    state: ConversationState, free: list[tuple[date, time]], *, requested: bool = False
) -> list[str]:
    """Return messages that make sense now, ready to be sent with one click."""
    said = next((m.content.lower() for m in reversed(state.dialogue) if m.role == "user"), "")
    if state.active_agent == "scheduling_agent" and state.selected_id:
        if state.visit_draft:
            return []  # the form is the next step
        if requested:
            return [text for text in _AFTER_REQUEST if text.lower() not in said]
        return [f"{long_date(day)} at {clock(at)}" for day, at in free]
    if state.active_agent == "property_agent" and state.selected_id:
        return [text for text in _ABOUT_LISTING if text.lower() not in said]
    if state.result_ids:
        options = ["Tell me about option 1"]
        if len(state.result_ids) < state.total_found:
            options.append("Show more options")
        if "pool" not in state.criteria.amenities:
            options.append("Only with a pool")
        return options
    return _START
