"""Emma without a model: finds the subject of the question and reads the listing."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from statistics import median

from app.agents.base import Outcome
from app.agents.deps import AgentDeps
from app.models import Property
from app.nlu import plain, result_reference
from app.nlu.search_terms import AMENITY_WORDS
from app.texts.formats import UTILITIES, amenity, area, join, long_date, money, name
from app.texts.replies import home

from .gaps import TOPICS


class Gap(str):
    """The name of something the listing does not say. It is not a sentence yet."""


@dataclass(frozen=True)
class Question:
    """What the customer asked, and the listing that has the answer."""

    text: str
    listing: Property
    similar: list[Property]
    today: date

    def quote(self, words: str) -> str | None:
        """Return the sentence of the advertiser that has one of the words."""
        for sentence in re.split(r"(?<=[.!?])\s+", self.listing.description or ""):
            if words and re.search(rf"\b(?:{words})\b", plain(sentence)):
                return f'The listing says: "{sentence}"'
        return None


def _rent(q: Question) -> str:
    if q.listing.price is None:
        return Gap("the rent")
    return f"The rent is {money(q.listing.price)} a month."


def _fair_price(q: Question) -> str:
    rents = [other.price for other in q.similar if other.price is not None]
    if q.listing.price is None or len(rents) < 3:
        return "There are not enough similar listings to compare the rent."
    middle = median(rents)
    if q.listing.price < middle * 0.95:
        position = "below"
    elif q.listing.price > middle * 1.05:
        position = "above"
    else:
        position = "close to"
    return (
        f"At {money(q.listing.price)} a month it is {position} the median of {money(middle)} for "
        f"{len(rents)} other listings in {q.listing.city} with the same type and number of bedrooms."
    )


def _count(number: float, noun: str) -> str:
    return f"{number:g} {noun}{'' if number == 1 else 's'}"


def _rooms(q: Question) -> str:
    beds, baths = q.listing.bedrooms, q.listing.bathrooms
    if beds is None or baths is None:
        return Gap("the number of rooms")
    if beds == 0:
        return f"It is a studio, with {_count(baths, 'bathroom')}."
    return f"It has {_count(beds, 'bedroom')} and {_count(baths, 'bathroom')}."


def _size(q: Question) -> str:
    if not q.listing.square_footage:
        return Gap("the size")
    return f"It has {area(q.listing.square_footage)}."


_PETS = {
    "no_pets": "No, pets are not allowed.",
    "dogs_allowed": "Dogs are allowed. The listing does not mention cats.",
    "cats_allowed": "Cats are allowed. The listing does not mention dogs.",
    "dogs_and_cats_allowed": "Yes, dogs and cats are allowed.",
    "small_pets_allowed": "Small pets are allowed. The size limit is not in the listing.",
}


def _pets(q: Question) -> str:
    return _PETS.get(q.listing.pet_policy or "") or Gap("the pet rules")


def _amenities(q: Question) -> str:
    if not q.listing.amenities:
        return Gap("the amenities")
    asked = [code for words, code in AMENITY_WORDS if re.search(rf"\b(?:{words})\b", q.text)]
    if not asked:
        return f"It has {join([amenity(code) for code in q.listing.amenities])}."
    present = join([amenity(code) for code in asked if code in q.listing.amenities])
    absent = join([amenity(code) for code in asked if code not in q.listing.amenities], "or")
    sentences = [
        f"Yes, the listing mentions {present}." if present else "",
        f"The listing does not mention {absent}." if absent else "",
    ]
    return " ".join(filter(None, sentences))


def _utilities(q: Question) -> str:
    included = q.listing.utilities_included
    if included is None:
        return Gap("which utilities are included")
    if not included:
        return "No utilities are included in the rent."
    return f"The rent includes {join([name(UTILITIES, item) for item in included])}."


def _availability(q: Question) -> str:
    day = q.listing.available_from
    if day is None:
        return Gap("when it is available")
    if day <= q.today:
        return "It is available now."
    return f"It will be available on {long_date(day)}."


def _lease(q: Question) -> str:
    if not q.listing.lease_months:
        return Gap("the lease length")
    return f"The lease is for {q.listing.lease_months} months."


def _address(q: Question) -> str:
    return f"It is at {q.listing.formatted_address}."


def _contact(q: Question) -> str:
    office = q.listing.listing_office or q.listing.listing_agent
    details = [d for d in (office.name, office.phone, office.email) if d] if office else []
    if not details:  # there is no office to confirm anything with
        return "The listing has no contact. You can request a visit here."
    return f"The contact in the listing is {', '.join(details)}."


def _distance(q: Question) -> str:
    if "beach_access" in (q.listing.amenities or []) and "beach" in q.text:
        return "Yes, the listing mentions beach access."
    return q.quote(r"transportation|walking distance|waterfront|in the heart") or (
        f"The listing does not give distances. The address is {q.listing.formatted_address}, so a "
        "map can help."
    )


def _age(q: Question) -> str:
    if not q.listing.year_built:
        return Gap("when it was built")
    return f"It was built in {q.listing.year_built}."


def _photos(_: Question) -> str:
    return "This listing has no photos. A visit is the best way to see the home."


def _children(_: Question) -> str:
    return (
        "US fair housing rules, with few exceptions, do not let a landlord refuse families with "
        "children."
    )


def _neighborhood(_: Question) -> str:
    return (
        "I cannot assess safety, schools or who lives in the area, because US fair housing rules "
        "do not allow it. The city publishes data about this."
    )


# "How much is it?" is about the rent, unless the message names something else that costs money.
_RENT = r"rent|total"
_WITH_FEES = r"(?:with|including) (?:the |all )?fees"
_HOW_MUCH = r"price|cost|how much"
_KIDS = r"(?:kids?|child(?:ren)?|babies|baby)"
_SUBJECTS: list[tuple[str, Callable[[Question], str]]] = [
    (
        r"safe|safety|dangerous|crimes?|violen\w+|schools?|neighbors|"
        r"(?<!which )(?<!what )neighborhood",
        _neighborhood,
    ),
    (
        rf"(?:allow|accept|welcome)\w*\b.{{0,20}}\b{_KIDS}|{_KIDS} (?:are )?(?:ok|allowed|welcome)",
        _children,
    ),
    (r"fair|worth|expensive|overpriced|cheap|good (?:deal|price)|median", _fair_price),
    (f"{_RENT}|{_HOW_MUCH}", _rent),
    (r"pets?|animals?|dogs?|cats?|puppy|puppies|kittens?", _pets),
    (r"bedrooms?|bathrooms?|beds?|baths?|how many rooms", _rooms),
    (r"size|square|sq ?ft|sq|m2|how (?:big|large)", _size),
    (r"inclu\w+|utilit\w+|bills?|water|gas|electricity|internet|wi-?fi|cable", _utilities),
    (r"available|availability|move|moving", _availability),
    (r"lease|contract|months|month[- ]to[- ]month|short[- ]term", _lease),
    (r"address|where|location|located|(?:which|what) neighborhood|zip code", _address),
    (
        r"near\w*|close to|closest|far|distance|walk\w*|metro|subway|bus|train|transit|"
        r"transport\w*|(?<!access to )the beach|to beach|supermarkets?|grocer\w+|airport|"
        r"restaurants?|hospital|downtown|shops|stores?|mall",
        _distance,
    ),
    (
        r"contact|phone|e-?mail|agent|landlord|owner|realtor|broker|who listed|"
        r"who(?: is|'s) renting",
        _contact,
    ),
    (r"built|how (?:old|new)", _age),
    (r"photos?|pictures?|images?|videos?|virtual tour", _photos),
    ("|".join([r"amenit\w+|features", *(words for words, _ in AMENITY_WORDS)]), _amenities),
]
_ABOUT = re.compile(
    r"\b(?:tell me|know more|more about|details?|summary|overview|info\w*|descri\w+)\b"
)


def _asks(words: str, text: str) -> bool:
    return bool(re.search(rf"\b(?:{words})\b", text))


def about_listing(message: str) -> bool:
    """Tell whether a message asks something about a home."""
    text, subjects = plain(message), [words for words, _ in _SUBJECTS]
    return any(_asks(words, text) for words in [*(topic.words for topic in TOPICS), *subjects])


def _compose(answers: list[str]) -> str:
    """Join the answers, with everything the listing does not say in one sentence at the end."""
    said = [answer for answer in answers if not isinstance(answer, Gap)]
    if gaps := [answer for answer in answers if isinstance(answer, Gap)]:
        said.append(f"The listing does not mention {join(gaps)}. The listing office can tell you.")
    return " ".join(said)


def _answers(q: Question) -> list[str]:
    """Answer up to three subjects of the message, and name what nobody can answer."""
    text, missing, other_price = q.text, [], False
    for topic in TOPICS:
        # The words leave the text, so that "the price of parking" is not also about the rent.
        text, found = re.subn(rf"\b(?:{topic.words})(?!\w)", " ", text)
        if found:
            missing.append(q.quote(topic.quote) or Gap(topic.missing))
            other_price = other_price or topic.money
    asked = [answer for words, answer in _SUBJECTS if _asks(words, text)]
    rent_named = _asks(_RENT, text) or _asks(_WITH_FEES, q.text)
    if _rent in asked and (_fair_price in asked or (other_price and not rent_named)):
        asked.remove(_rent)
    return [answer(q) for answer in asked[:3]] + missing[:3]


async def answer_property(deps: AgentDeps) -> Outcome:
    """Answer with what the listing says, or say that the question was not understood."""
    listing = deps.listing
    if listing is None:
        return "This listing is no longer available. Shall we look for another one?"
    today = deps.visits.now(listing).date()
    question = Question(plain(deps.message), listing, deps.similar, today)
    if answers := _answers(question):
        return _compose(answers)
    if not (_ABOUT.search(question.text) or result_reference(deps.message)):
        return (
            "I did not understand the question. I can tell you about the rent, pets, amenities, "
            "what is included, the lease or a visit."
        )
    summary = _compose([answer(question) for answer in (_rent, _rooms, _size)])
    return (
        f"About {home(listing)}: {summary[0].lower()}{summary[1:]} Ask me about pets, amenities, "
        "what is included, the lease or a visit."
    )
