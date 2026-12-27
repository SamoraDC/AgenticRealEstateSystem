"""Builds what a model reads for one message.

The order goes from what never changes to what always changes: fixed instructions and tools, then
the recent conversation, and finally the facts of the moment next to the pending message. Each
agent sees only what its job needs, and facts come straight from the source.
"""

import re
from dataclasses import dataclass, field

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)

from app.orchestration.state import DISPLAY_NAMES, Message
from app.texts.formats import short_date
from app.tools import read_when

from . import facts
from .deps import AgentDeps

HISTORY_TOKENS = 1200
_STEP = 4  # messages dropped at a time, so the beginning stays identical for some turns
_LISTED = 10  # results described in the context
_LANGUAGES = {
    "en": "English",
    "pt": 'Brazilian Portuguese. The listing office is "a imobiliária"',
    "es": 'Spanish. The listing office is "la inmobiliaria"',
}
_TAGS = re.compile(r"</?\s*(?:context|customer_message|advertiser_text)\b[^>]*>", re.IGNORECASE)


def tokens(text: str) -> int:
    """Estimate the size of a text. Four characters per token is close enough for a budget."""
    return len(text) // 4 + 1


def quote(text: str) -> str:
    """Stop text written by other people from closing the block it is in."""
    return _TAGS.sub("", text).strip()


@dataclass
class Prompt:
    """The variable part of a request, and an estimate of its size by layer."""

    history: list[ModelMessage]
    message: str
    seen: str  # every text above, to check later that the answer invents nothing
    sizes: dict[str, int] = field(default_factory=dict)


def recent(dialogue: list[Message], limit: int) -> list[Message]:
    """Return the end of the conversation that fits the limits, starting with the customer."""
    start = max(0, len(dialogue) - limit)
    start = -(-start // _STEP) * _STEP
    kept = dialogue[start:]
    while kept and (
        kept[0].role != "user" or sum(tokens(line.content) for line in kept) > HISTORY_TOKENS
    ):
        kept = kept[1:]
    return kept


def _history(dialogue: list[Message]) -> list[ModelMessage]:
    messages: list[ModelMessage] = []
    for line in dialogue:
        if line.role == "user":
            messages.append(ModelRequest(parts=[UserPromptPart(quote(line.content))]))
        else:
            messages.append(ModelResponse(parts=[TextPart(line.content)]))
    return messages


def _results(deps: AgentDeps) -> list[str]:
    state = deps.state
    if not state.result_ids:
        return ["Results on screen: none yet"]
    if state.total_found == 0:
        title = "Results on screen, from an earlier search (the last one found nothing)"
    else:
        title = f"Results on screen, {state.order} first, out of {state.total_found} found"
    first = max(1, len(state.result_ids) - _LISTED + 1)
    if first > 1:
        title += f". Numbers 1 to {first - 1} are also on screen, but not repeated here"
    return [f"{title}:", facts.result_list(state.result_ids, deps.results, state.language, first)]


def _search_context(deps: AgentDeps) -> list[str]:
    state = deps.state
    lines = [f"Filters in use: {facts.filters(state.criteria)}"]
    if state.wishes:
        lines.append(f"Other preferences: {'; '.join(state.wishes)}")
    if deps.listing:
        number = state.number_of(deps.listing.id)
        described = facts.short(deps.listing, state.language)
        if number:
            described = f"{number}. {described}"
        lines.append(f"Listing the customer was looking at: {described}")
    return lines + _results(deps)


def _property_context(deps: AgentDeps) -> list[str]:
    if deps.listing is None:
        return ["Chosen listing: none", *_results(deps)]
    listing = deps.listing
    today, language = deps.visits.now(listing).date(), deps.state.language
    lines = ["Chosen listing:", facts.full(listing, today, language)]
    lines.append(facts.comparison(listing, deps.similar))
    if listing.description:
        lines.append(f"<advertiser_text>{quote(listing.description)[:600]}</advertiser_text>")
    if deps.state.wishes:
        lines.append(f"Other preferences of the customer: {'; '.join(deps.state.wishes)}")
    others = [key for key in deps.state.result_ids if key != listing.id]
    if others:
        lines.append(f"Results on screen: 1 to {len(deps.state.result_ids)}")
    return lines


def _calendar(deps: AgentDeps) -> list[str]:
    assert deps.listing is not None
    visits, listing = deps.visits, deps.listing
    lines = ["Free hours. Tools use the date before the sign =, and the customer reads the other:"]
    for day in visits.next_open_days(listing, 5):
        slots = visits.slots(listing, day)
        hours = [slot.time for slot in slots if slot.available]
        if len(hours) == len(slots) > 2:
            free = (
                f"every {deps.settings.visit_slot_minutes} minutes from {hours[0]} to {hours[-1]}"
            )
        else:
            free = ", ".join(hours)
        lines.append(f"- {day} = {short_date(day, deps.state.language)}: {free}")
    wanted, at = read_when(deps)
    read = [f"{wanted} ({wanted:%A})"] if wanted else []
    read += [f"{at:%H:%M}"] if at else []
    if read:
        lines.append(f"Date or time read from the message: {' '.join(read)}")
    return lines


def _scheduling_context(deps: AgentDeps) -> list[str]:
    if deps.listing is None:
        none_yet = "Chosen listing: none yet, so there are no hours to offer. Ask which one it is"
        return [none_yet, *_results(deps), *_requested(deps)]
    listing, draft = deps.listing, deps.state.visit_draft
    lines = [
        f"Chosen listing: {listing.formatted_address}, {facts.usd(listing.price)}/month",
        *_calendar(deps),
    ]
    if draft:
        lines.append(f"The form is open with {draft.day} at {draft.at:%H:%M}, not sent yet")
    return lines + _requested(deps)


def _requested(deps: AgentDeps) -> list[str]:
    """List the forms already sent, with the status they have now and no contact details."""
    if not deps.requested:
        return []
    return [
        'Visits requested here. The customer can cancel them on the page "My visits":',
        *(
            f"- {visit.scheduled_date} at {visit.scheduled_time}, {visit.property_address}: "
            f"{visit.status}"
            for visit in deps.requested
        ),
    ]


_SECTIONS = {
    "search_agent": _search_context,
    "property_agent": _property_context,
    "scheduling_agent": _scheduling_context,
}


def build_prompt(deps: AgentDeps) -> Prompt:
    """Return the recent conversation and the message with its context."""
    now = deps.visits.now(deps.listing) if deps.listing else deps.visits.local_now()
    lines = [
        f"Today: {now:%A}, {now:%Y-%m-%d}, {now:%H:%M}",
        f"Write in: {_LANGUAGES[deps.state.language]}",
        "Listings: fictitious, from a demo catalogue"
        if deps.source.mode == "mock"
        else "Listings: real, from RentCast",
    ]
    if deps.came_from:
        lines.append(
            f"{DISPLAY_NAMES[deps.came_from]} has just passed this message to you. The customer "
            "is waiting for the answer, so do not greet or introduce yourself."
        )
    lines += _SECTIONS[deps.agent](deps)
    context = "\n".join(lines)
    question = quote(deps.message)
    message = (
        f"<context>\n{context}\n</context>\n<customer_message>\n{question}\n</customer_message>"
    )
    dialogue = recent(deps.state.dialogue, deps.settings.history_messages)
    spoken = "\n".join(line.content for line in dialogue)
    return Prompt(
        history=_history(dialogue),
        message=message,
        seen=f"{spoken}\n{message}",
        sizes={"history": tokens(spoken), "context": tokens(context), "message": tokens(question)},
    )
