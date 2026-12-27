"""What customers ask and no source of listings answers.

Naming the gap ("the listing does not say whether there is an elevator") helps more than a summary
of the listing, and invents nothing. The advertiser sometimes mentions the subject in the
description, so a topic may also say which words are worth quoting.
"""

from typing import NamedTuple


class Topic(NamedTuple):
    """Words of a question, and the name of what is missing."""

    words: str
    missing: str
    quote: str = ""  # words of the description that are worth quoting
    money: bool = False  # "how much is it?" asks about this, not about the rent


TOPICS = [
    Topic(r"(?:renters?'? |home )?insurance", "whether insurance is required", money=True),
    Topic(r"(?:security |pet )?deposits?", "the deposit", money=True),
    Topic(
        r"(?:cost|price|much)(?: \w+){0,3} (?:parking|garage)(?: (?:space|spot)s?)?",
        "the price of parking",
        money=True,
    ),
    Topic(r"(?:\w+ )?fees?|hoa", "the fees", money=True),
    Topic(
        r"negotia\w+|discounts?|(?:lower|reduce) the (?:price|rent)",
        "whether the rent is negotiable",
        money=True,
    ),
    Topic(
        r"income|credit(?: score| check)?|cosigners?|guarantors?|documents?|paperwork|"
        r"requirements?|background check",
        "what is required to rent it",
        money=True,
    ),
    Topic(r"furnish\w*|unfurnished|furniture", "whether it is furnished", quote=r"furnished"),
    Topic(
        r"(?:what|which|first|second|third|top|ground|last|high) floor|floor plan",
        "which floor it is on",
    ),
    Topic(r"elevators?|lift", "whether there is an elevator"),
    Topic(
        r"balcon(?:y|ies)|terrace|patio|garden|(?:back)?yard",
        "whether there is a balcony or a garden",
        quote=r"balcon\w+|terrace|patio|backyard|outdoor",
    ),
    Topic(
        r"dishwasher|fridge|refrigerator|stove|oven|kitchen|appliances|microwave",
        "what the kitchen has",
        quote=r"kitchen|appliances",
    ),
    Topic(  # "parking" stays in the text, so that the question about parking is answered too
        r"how many(?= parking| cars| garage)", "how many parking spaces there are"
    ),
    Topic(r"smok\w+", "the smoking rules"),
    Topic(r"sublet\w*|sublease|airbnb", "the rules about subletting"),
    Topic(
        r"paint\w*|renovat\w+|decorate|(?:make|making) changes",
        "whether changes to the home are allowed",
    ),
    Topic(r"nois\w+|quiet|loud", "how quiet it is", quote=r"quiet"),
    Topic(
        r"natural light|sunlight|sunny|bright",
        "how much natural light it gets",
        quote=r"natural light|bright|windows",
    ),
    Topic(
        r"(?<!ocean )(?<!sea )views?(?! of the (?:ocean|sea))",
        "what the view is like",
        quote=r"views?|waterfront",
    ),
    Topic(r"wheelchair|accessib\w+", "whether it is wheelchair accessible"),
]
