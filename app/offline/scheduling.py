"""Mike without a model: reads the day and the hour, and offers what is free."""

from datetime import date, time

from app.agents.base import Outcome
from app.agents.deps import AgentDeps
from app.data import VisitProblem
from app.models import Appointment
from app.nlu import Language, parse_date, parse_period, parse_time
from app.texts.formats import Text, clock, join, long_date, short_date
from app.tools import CannotHandOver, free_hours, hand_over, propose_visit

from .property import about_listing

_WHY_NOT: dict[str, Text] = {
    "closed": {
        "en": "There are no visits on {day}.",
        "pt": "Não há visitas nesse dia ({day}).",
        "es": "No hay visitas ese día ({day}).",
    },
    "past": {
        "en": "{day} is in the past.",
        "pt": "{day} já passou.",
        "es": "{day} ya pasó.",
    },
    "too_soon": {
        "en": "That is too soon, since visits need some hours of notice.",
        "pt": "Esse horário está muito em cima, porque a visita precisa de algumas horas de "
        "antecedência.",
        "es": "Es demasiado pronto, porque la visita necesita algunas horas de antelación.",
    },
    "too_far": {
        "en": "The calendar is not open yet for {day}.",
        "pt": "A agenda ainda não está aberta para {day}.",
        "es": "La agenda todavía no está abierta para el {day}.",
    },
    "not_offered": {
        "en": "No visit starts at that time.",
        "pt": "Nenhuma visita começa nesse horário.",
        "es": "Ninguna visita empieza a esa hora.",
    },
    "taken": {
        "en": "That time was already taken.",
        "pt": "Esse horário já foi reservado.",
        "es": "Esa hora ya está ocupada.",
    },
}
_CHOOSE: Text = {
    "en": "Which of the listings would you like to visit? Tell me its number, from 1 to {n}.",
    "pt": "Qual dos imóveis você quer visitar? Me diga o número, de 1 a {n}.",
    "es": "¿Cuál de los inmuebles quieres visitar? Dime el número, del 1 al {n}.",
}
_FIND: Text = {
    "en": "First we need a listing to visit. Which area and price are you looking for?",
    "pt": "Primeiro precisamos de um imóvel para visitar. Que região e preço você procura?",
    "es": "Primero necesitamos un inmueble para visitar. ¿Qué zona y precio buscas?",
}
_HOURS: Text = {
    "en": "On {day} these times are free: {hours}. Which one do you prefer?",
    "pt": "Para {day}, estão livres: {hours}. Qual você prefere?",
    "es": "Para el {day} están libres: {hours}. ¿Cuál prefieres?",
}
_DAYS: Text = {
    "en": "The next free days are {days}. Which day and time work for you?",
    "pt": "Os próximos dias livres são {days}. Qual dia e hora ficam bons para você?",
    "es": "Los próximos días libres son {days}. ¿Qué día y hora te vienen bien?",
}
_DAYS_AT: Text = {
    "en": "At {hour} the next free days are {days}. Which one do you prefer?",
    "pt": "Às {hour}, os próximos dias livres são {days}. Qual você prefere?",
    "es": "A las {hour}, los próximos días libres son {days}. ¿Cuál prefieres?",
}


_ALREADY_SENT: Text = {
    "en": "Your request for {when} is waiting for the listing office. To cancel it, open the My "
    "visits page. To add another visit, tell me the day and time.",
    "pt": "Seu pedido para {when} aguarda a imobiliária. Para cancelar, abra a página Minhas "
    "visitas. Para pedir outra visita, me diga o dia e a hora.",
    "es": "Tu solicitud para el {when} espera a la inmobiliaria. Para cancelarla, abre la página "
    "Mis visitas. Para pedir otra visita, dime el día y la hora.",
}
_AT: Text = {"en": "{day} at {hour}", "pt": "{day}, às {hour}", "es": "{day} a las {hour}"}


def _already_sent(deps: AgentDeps, visits: list[Appointment]) -> str:
    language = deps.state.language
    when = [
        _AT[language].format(
            day=long_date(visit.scheduled_date, language),
            hour=clock(time.fromisoformat(visit.scheduled_time), language),
        )
        for visit in visits
    ]
    return _ALREADY_SENT[language].format(when=join(when, language))


def _days(deps: AgentDeps, at: time | None = None) -> str:
    assert deps.listing is not None
    language = deps.state.language
    days = deps.visits.next_open_days(deps.listing, 10)
    if at:
        matching = [day for day in days if at in free_hours(deps, day)]
        if matching:
            text = join([short_date(day, language) for day in matching[:3]], language)
            return _DAYS_AT[language].format(hour=clock(at, language), days=text)
    text = join([short_date(day, language) for day in days[:3]], language)
    return _DAYS[language].format(days=text)


def _refuse(problem: VisitProblem, day: date | None, language: Language) -> str:
    text = long_date(day, language) if day else ""
    sentence = _WHY_NOT[problem.code][language].format(day=text)
    return sentence[0].upper() + sentence[1:]


async def answer_scheduling(deps: AgentDeps) -> Outcome:
    """Prepare the visit when the day and the hour are known. Otherwise ask for what is missing."""
    state, listing = deps.state, deps.listing
    language = state.language
    if listing is None:
        if state.result_ids:
            return _CHOOSE[language].format(n=len(state.result_ids))
        return _FIND[language]

    draft = state.visit_draft
    day = parse_date(deps.message, deps.visits.now(listing).date(), language)
    at, period = parse_time(deps.message), parse_period(deps.message)
    if day is None and at is None and period is None and about_listing(deps.message):
        try:
            return hand_over(deps, "property_agent", "question about the listing")
        except CannotHandOver:
            pass
    if draft:  # "make it 3 pm" changes only the hour of the draft
        day, at = day or (draft.day if at else None), at or (draft.at if day else None)

    if day and at:
        with deps.trace.tool(
            deps.agent, "prepare_visit", {"day": str(day), "hour": f"{at:%H:%M}"}
        ) as call:
            try:
                visit = propose_visit(deps, day, at)
            except VisitProblem as problem:
                call.result = problem.code
                refusal = _refuse(problem, day, language)
                if problem.code in ("not_offered", "taken", "too_soon"):
                    free = [clock(hour, language) for hour in free_hours(deps, day)]
                    if free:
                        options = _HOURS[language].format(
                            day=long_date(day, language), hours=join(free, language)
                        )
                        return f"{refusal} {options}"
                return f"{refusal} {_days(deps)}"
            call.result = "form ready"
            return visit
    if day:
        try:
            hours = free_hours(deps, day)
        except VisitProblem as problem:
            return f"{_refuse(problem, day, language)} {_days(deps)}"
        if period:
            hours = [hour for hour in hours if period[0] <= hour < period[1]] or hours
        if hours:
            offered = join([clock(hour, language) for hour in hours], language)
            return _HOURS[language].format(day=long_date(day, language), hours=offered)
    waiting = [visit for visit in deps.requested if visit.status == "pending"]
    if waiting and at is None:
        return _already_sent(deps, waiting)
    return _days(deps, at)
