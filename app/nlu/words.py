"""What every reader shares: plain text, what a number may count, and a test for English."""

import re
import unicodedata

# What a number may be counting. "House 2 bedrooms" is not listing 2, "the 2 houses" is not the 2nd
# of the month and "at 3 places" is not three o'clock.
COUNTED = (
    r"[\s-]*(?:\+|or more)?[\s-]*"
    r"(?:bed\w*|br|bd|bath\w*|ba|cars?|floors?|stor(?:y|ies)|minutes?|mins?|hours?|hrs?|km|miles?|"
    r"met(?:er|re)s?|m2|sq|square|feet|ft|thousand|k|dollars?|people|persons?|adults?|children|"
    r"kids?|years?|months?|weeks?|days?|nights?|options?|houses?|homes?|apartments?|condos?|"
    r"studios?|lofts?|ones?|listings?|places?|units?|buildings?|visits?|tours?|others?|dogs?|cats?|"
    r"pets?|street|ave(?:nue)?|\w+est|of (?:the|them|these|those))\b"
)

# Words that English texts about homes can hardly avoid, and that other languages do not have.
_COMMON = re.compile(
    r"\b(?:about|all|allowed|and|any|are|at|available|be|bedrooms?|but|by|can|days?|does|for|from|"
    r"get|has|have|here|hi|home|how|i|if|in|is|it|its|let|listings?|month|more|my|not|of|office|on|"
    r"one|or|other|out|rent|says|show|sorry|than|thank|that|the|there|these|they|this|time|to|"
    r"until|up|visit|was|we|what|when|which|will|with|would|yes|you|your)\b"
)


def plain(text: str) -> str:
    """Lowercase, without accents and with single spaces."""
    text = text.replace("\u2019", "'")  # the apostrophe that phones write, as in "I\u2019m"
    without_accents = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", without_accents).strip().lower()


def in_english(text: str) -> bool:
    """Tell whether a text looks like English. A few words, such as names, always do."""
    words = re.findall(r"[a-z]+", plain(text))
    return len(words) < 5 or 10 * len(_COMMON.findall(" ".join(words))) >= len(words)
