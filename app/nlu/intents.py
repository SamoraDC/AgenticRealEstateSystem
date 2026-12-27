"""High precision intents. When a sentence is not clear, the answer is ``None``.

The router acts on these without asking a model, so a wrong guess costs more than a missed one.
"""

import re
from typing import Literal

from .dates import WEEKDAY
from .search_terms import only_filters
from .words import COUNTED, plain

Intent = Literal["search", "listing", "visit"]

_HOME = r"(?:apartment|house|home|place|studio|loft|condo|townhouse|penthouse|property|unit)"
_IT = rf"(?:it|(?:the|this|that) {_HOME})"
_VISIT_NOUN = r"(?:visits?|tours?|viewings?|showings?|appointments?)"

_VISIT = [
    rf"\b(?:schedule|book|arrange|set up|request)\b.{{0,25}}\b{_VISIT_NOUN}\b",
    r"\b(?:(?:want|like|love) to|(?:can|could|may) (?:i|we)) "
    r"(?:visit|tour|see (?:\w+ ){1,3}in person)\b",
    rf"\bwhen can (?:i|we) (?:visit|tour|come|see {_IT})\b",
    rf"\b(?:go|come) (?:and )?see {_IT}\b",
    # "Can I see it tomorrow?" is a visit, and "can I see it on the map?" is not
    rf"\bsee {_IT} (?:on |this )?(?:today|tomorrow|week(?:end)?|next week|{WEEKDAY})\b",
    rf"\b(?:available|free) (?:times|hours|slots)\b.{{0,20}}\b{_VISIT_NOUN}\b",
    # A visit already requested
    rf"\b(?:cancel\w*|change|move|reschedule)\b.{{0,20}}\b{_VISIT_NOUN}\b",
    rf"\b(?:when|where|status)\b.{{0,20}}\bmy {_VISIT_NOUN}\b",
]

_LOOKING_FOR_HOMES = [
    rf"\b(?:{verbs})\b.{{0,30}}\b(?:{homes})\b.{{0,60}}\b(?:in|under|with|for|near|below|up to)\b"
    for verbs, homes in (
        (
            r"find|search\w*|looking|show me|i need|i want",
            r"apartments?|houses?|condos?|studios?|lofts?|penthouses?|townhouses?|homes?|places?|"
            r"listings?",
        ),
        # "Is there a place for my car?" is not about homes
        (
            r"do you have|is there|are there",
            r"apartments?|houses?|condos?|studios?|lofts?|penthouses?|townhouses?|homes|listings?",
        ),
    )
]
# "Is there a balcony in the apartment?" is about one home. It does not look for others.
_ONE_HOME = re.compile(rf"\b(?:the|this|that) {_HOME}\b")
# "Is it more expensive than other listings?" compares. It does not ask to see them.
_NOT_COMPARED = (
    r"(?<!to )(?<!than )(?<!with )(?<!to the )(?<!than the )(?<!with the )(?<!compare the )"
)
_HOMES = r"(?:listings|options|homes|houses|apartments|condos|studios|places)"
_THINGS = r"(?:something|anything)"
_NEW_SEARCH = [
    r"\b(?:new search|start over)\b",
    rf"\b{_NOT_COMPARED}other {_HOMES}\b",
    rf"\b(?:see|show me|have|there) (?:some |any )?more {_HOMES}\b",
    rf"\b{_THINGS} (?:cheaper|bigger|larger|smaller|newer|closer|quieter)\b",
    rf"\bcheaper (?:ones|{_HOMES})\b",
    r"\bwhat else (?:do you have|is there|is available)\b",
    # "I need something in writing" is not about homes
    rf"\b(?:find|looking for|show me|i need|i want|do you have) {_THINGS} "
    r"(?:in|with|near|close to|around|under|below|up to)\b(?! writing)",
    r"\b(?:anything|something|another|others?|more|any) (?:\w+ )?"
    r"(?:similar|like (?:this|it|that))\b",
]

_NUMBERED = re.compile(
    r"#\s*(\d{1,2})\b|\b(?:option|number|result|listing|property|apartment|house)\s*(?:no\.?\s*)?#?"
    rf"(\d{{1,2}})\b(?!{COUNTED}|[.,/:]\d)"
)
_ORDINALS = ("first", "second", "third", "fourth", "fifth")
_ORDINAL = "|".join(_ORDINALS)
# "The first floor", "the first month" and "on the first" are not the first listing.
_IN_ORDER = re.compile(
    rf"\b({_ORDINAL}) (?:one|option|listing|result)\b"
    rf"|\bthe ({_ORDINAL}) (?:home|house|apartment|condo|studio|loft|penthouse|townhouse|property)\b"
    rf"|(?<!\bon )(?<!\bby )(?<!until )(?<!from )\bthe ({_ORDINAL})(?=\W*$)"
)


def result_reference(message: str) -> int | None:
    """Return the number in "option 2", "#3" or "the first one"."""
    text = plain(message)
    if match := _NUMBERED.search(text):
        return int(match[1] or match[2])
    if match := _IN_ORDER.search(text):
        return _ORDINALS.index(match[1] or match[2] or match[3]) + 1
    return None


# "I don't want to visit yet" is not a request to visit, nor is "I didn't like option 2" about it.
_NEGATION = re.compile(
    r"\b(?:not|never|without|(?:do|does|did|is|are|was|were|ca|wo|would|have|has)n'?t)\b"
)


def read_intent(message: str) -> Intent | None:
    """Return what the customer wants, only when the sentence leaves no doubt."""
    text = plain(message)
    if _NEGATION.search(text):
        return None
    if any(re.search(pattern, text) for pattern in _VISIT):
        return "visit"
    looking = any(re.search(p, text) for p in _LOOKING_FOR_HOMES) or only_filters(message)
    if (looking and not _ONE_HOME.search(text)) or any(re.search(p, text) for p in _NEW_SEARCH):
        return "search"
    if result_reference(message) is not None:
        return "listing"
    return None
