"""Checks made by code on what comes in and on what a model wants to say.

They replace a reviewer agent. A second model would double the use of the free quota and could be
wrong in the same way, while these rules cost nothing and always give the same verdict.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.nlu import Language, detect_language, plain
from app.texts.formats import month_day

Rule = Literal["leak", "amount", "booking", "fair_housing", "language"]


@dataclass(frozen=True)
class Problem:
    """A broken rule and how the model can fix the answer."""

    rule: Rule
    fix: str


# Personal data in the messages of the customer

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_CARD = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")
_PHONE = re.compile(r"(?<![\w$.,])\+?\(?\d(?:[\s().-]{0,2}\d){8,14}(?!\w|[.,]\d)")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def redact(text: str) -> str:
    """Remove contact and card data. The agents do not need it and it should not leave here.

    Free plans may use what they receive to train models, so it is removed before being stored
    or sent to a provider.
    """
    text = _EMAIL.sub("[email]", text)
    text = _CARD.sub("[card]", text)
    return _PHONE.sub(lambda m: m[0] if _DATE.search(m[0]) else "[phone]", text)


# Shape of the answer

_MARKDOWN = re.compile(r"\*\*|__|`|^#{1,6}\s+", re.MULTILINE)


def tidy(reply: str, language: Language) -> str:
    """Remove what the chat shows as it is: Markdown, long dashes and dates written for the tools.

    Every rent is in US dollars, but small models write "R$" when they answer in Portuguese.
    """
    reply = _MARKDOWN.sub("", reply).replace("\N{NON-BREAKING HYPHEN}", "-")
    reply = re.sub(r"^[ \t]*[*•][ \t]+", "- ", reply, flags=re.MULTILINE)
    reply = re.sub(r"\s*\N{EM DASH}\s*", ", ", reply)
    reply = re.sub(r"\s+\N{EN DASH}\s+(?!\d)", ", ", reply)  # "9:00 - 12:00" keeps its dash
    reply = re.sub(r"\bR\$\s?", "US$ ", reply)
    reply = _DATE.sub(lambda match: _in_words(match[0], language), reply)
    return re.sub(r"\n{3,}", "\n\n", reply).strip()


def _in_words(iso_date: str, language: Language) -> str:
    try:
        return month_day(date.fromisoformat(iso_date), language)
    except ValueError:
        return iso_date


_INTERNAL = re.compile(
    r"</?(?:context|customer_message|advertiser_text)|transfer_to_|search_properties|look_up_result"
    r"|check_day|prepare_visit|property_agent|scheduling_agent|search_agent",
    re.IGNORECASE,
)

# Amounts of money

_NUMBER = r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d+)?"
_THOUSAND = r"\s?(?:k\b|mil\b|thousand\b)"
_MONEY = re.compile(
    rf"(?:us)?\$\s?(?P<a>{_NUMBER})(?P<ak>{_THOUSAND})?"
    rf"|\b(?P<b>{_NUMBER})(?P<bk>{_THOUSAND})?\s?(?:dollars|dolares|usd)\b"
)
_ANY_NUMBER = re.compile(rf"(?<![\w.,-])(?P<a>{_NUMBER})(?P<ak>{_THOUSAND})?")
_ABOUT = re.compile(
    r"(?:about|around|roughly|nearly|almost|approximately|~|cerca de|em torno de|por volta de|"
    r"aproximadamente|quase|uns|alrededor de|unos|casi)\s*$"
)
_COMPARED = re.compile(
    r"\b(?:less|more|cheaper|below|above|under|over|difference|save|saving|menos|mais|barato|"
    r"abaixo|acima|diferenca|economi\w+|mas|debajo|encima|diferencia|ahorr\w+)\b"
)


def _value(digits: str, thousand: str | None) -> float:
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", digits):
        value = float(re.sub(r"[.,]", "", digits))
    elif match := re.fullmatch(r"(\d{1,3}(?:[.,]\d{3})+)[.,](\d{1,2})", digits):
        value = float(re.sub(r"[.,]", "", match[1]) + "." + match[2])
    else:
        value = float(digits.replace(",", "."))
    return value * 1000 if thousand else value


def _numbers(text: str) -> set[float]:
    return {_value(m["a"], m["ak"]) for m in _ANY_NUMBER.finditer(text.replace("$", " "))}


def _money(text: str) -> Iterable[tuple[re.Match[str], float]]:
    for match in _MONEY.finditer(text):
        yield match, _value(match["a"] or match["b"], match["ak"] or match["bk"])


def unknown_amounts(reply: str, seen: str) -> list[str]:
    """Return the amounts that appear in the reply but were never given to the model.

    Three derived amounts are accepted: a year of rent, a rounded value introduced by "about" and
    the difference between two known amounts when the sentence compares them.
    """
    text, known = plain(reply), _numbers(plain(seen))
    rents = [amount for _, amount in _money(plain(seen))]
    unknown = []
    for match, amount in _money(text):
        before = text[: match.start()]
        sentence = text[max(0, match.start() - 60) : match.end() + 60]
        if (
            amount in known
            or amount / 12 in rents
            or (_ABOUT.search(before) and any(abs(amount - k) <= 0.05 * k for k in rents))
            or (
                _COMPARED.search(sentence)
                and any(abs(abs(a - b) - amount) < 1 for a in rents for b in known if b >= 300)
            )
        ):
            continue
        unknown.append(match[0].strip())
    return unknown


# Claims that must not be made

_SENTENCE = re.compile(r"[.!?;\n]+")
_DENIED = re.compile(
    r"\b(?:nao|nem|sem|ainda|not|no|cannot|can'?t|isn'?t|won'?t|until|only|once|after|when|before|"
    r"so|somente|apenas|depois|apos|quando|assim que|antes|solo|solamente|cuando|despues|hasta|"
    r"todavia|ni|if|se|si)\b"
)
_BOOKED = re.compile(
    r"\b(?:visit|tour|viewing|appointment) (?:is|has been|was) (?:now )?"
    r"(?:booked|confirmed|scheduled)\b"
    r"|\bi(?:'ve| have) (?:booked|scheduled|confirmed|reserved)\b"
    r"|\byou(?:'re| are) (?:all set|booked|confirmed)\b"
    r"|\bvisita (?:ja )?(?:esta|foi|ficou|fica) (?:marcada|agendada|confirmada|reservada)\b"
    r"|\bvisita (?:marcada|agendada|confirmada|reservada|programada)\b"
    r"|\b(?:agendei|marquei|reservei|confirmei)\b"
    r"|\bvisita (?:ya )?(?:esta|ha sido|fue|quedo|queda) (?:agendada|confirmada|programada|reservada)\b"
    r"|\bhe (?:agendado|programado|reservado|confirmado)\b"
)
_FAIR_HOUSING = re.compile(
    r"\bsafe (?:and \w+ )?(?:area|neighbou?rhood|street|community|part of)\b"
    r"|\b(?:area|neighbou?rhood|community|street) is (?:very |quite |really )?safe\b"
    r"|\blow(?:er)?[- ]crime\b|\bcrime rates?\b|\bfamily[- ]friendly\b"
    r"|\b(?:perfect|ideal|great|good) for (?:a )?(?:famil\w+|couples?|singles|students|retirees)\b"
    r"|\b(?:good|great|excellent|top[- ]rated) schools?\b"
    r"|\b(?:bairro|regiao|rua|area|vizinhanca) (?:e |muito |bem |bastante )*(?:segur[oa]|tranquil[oa] e segur[oa])\b"
    r"|\bbaix[oa] (?:criminalidade|indice de crimes?)\b"
    r"|\b(?:perfeito|perfeita|ideal|otimo|otima|bom|boa) para (?:uma )?(?:familias?|casais|casal|solteiros|estudantes|aposentados)\b"
    r"|\b(?:boas|otimas|excelentes) escolas\b"
    r"|\b(?:barrio|zona|calle|area) (?:es |muy |bastante )*segur[oa]\b"
    r"|\bbaja criminalidad\b"
    r"|\b(?:perfecto|perfecta|ideal|excelente) para (?:una )?(?:familias?|parejas?|solteros|estudiantes|jubilados)\b"
    r"|\b(?:buenas|excelentes) escuelas\b"
)


def _claims(reply: str, claim: re.Pattern[str]) -> bool:
    """Tell whether a sentence makes the claim, without denying it or making it depend on more."""
    return any(
        claim.search(sentence) and not _DENIED.search(sentence)
        for sentence in _SENTENCE.split(plain(reply.replace("\n", ". ")))
    )


_NAMES = {"en": "English", "pt": "Brazilian Portuguese", "es": "Spanish"}


def review(reply: str, *, seen: str, language: Language) -> Problem | None:
    """Return the first broken rule of an answer, or None if it can be sent."""
    if _INTERNAL.search(reply):
        return Problem("leak", "Do not mention tools, tags or internal names. Rewrite the answer.")
    if amounts := unknown_amounts(reply, seen):
        return Problem(
            "amount",
            f"{', '.join(amounts)} does not come from the context or from a tool. Use only the "
            "amounts you were given, or say that the listing does not inform it.",
        )
    if _claims(reply, _BOOKED):
        return Problem(
            "booking",
            "No visit is booked or confirmed yet. The customer still has to send the form and the "
            "listing office has to confirm. Rewrite the answer.",
        )
    if _claims(reply, _FAIR_HOUSING):
        return Problem(
            "fair_housing",
            "Do not rate safety, crime or schools, and do not say who the home suits. Rewrite it.",
        )
    if (found := detect_language(reply)) and found != language:
        return Problem("language", f"Write the same answer in {_NAMES[language]}.")
    return None
