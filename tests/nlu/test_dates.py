"""Dates and times read from sentences. Today is Friday, December 25, 2026."""

from datetime import date, time

import pytest

from app.nlu import parse_date, parse_period, parse_time

TODAY = date(2026, 12, 25)


@pytest.mark.parametrize(
    ("message", "language", "expected"),
    [
        ("hoje", "pt", date(2026, 12, 25)),
        ("amanhã de manhã", "pt", date(2026, 12, 26)),
        ("tomorrow morning", "en", date(2026, 12, 26)),
        ("mañana por la mañana", "es", date(2026, 12, 26)),
        ("por la mañana", "es", None),
        ("depois de amanhã", "pt", date(2026, 12, 27)),
        ("terça às 14h", "pt", date(2026, 12, 29)),
        ("next monday", "en", date(2026, 12, 28)),
        ("sexta-feira", "pt", date(2027, 1, 1)),
        ("29/12 às 10:30", "pt", date(2026, 12, 29)),
        ("12/29 at 3", "en", date(2026, 12, 29)),
        ("el 5 de enero", "es", date(2027, 1, 5)),
        ("January 5th", "en", date(2027, 1, 5)),
        ("2027-01-04", "en", date(2027, 1, 4)),
        ("31/02", "pt", None),
        ("dia 28", "pt", date(2026, 12, 28)),
        ("on the 3rd", "en", date(2027, 1, 3)),
        ("tem 2 quartos?", "pt", None),
        ("dezembro 28", "pt", date(2026, 12, 28)),
        ("15 mar", "pt", date(2027, 3, 15)),
        ("Mar 5", "en", date(2027, 3, 5)),
        ("quinta que vem", "pt", date(2026, 12, 31)),
        ("May I visit on monday?", "en", date(2026, 12, 28)),
        # The day of the month says more than the weekday
        ("el martes 29", "es", date(2026, 12, 29)),
        ("el martes 5", "es", date(2027, 1, 5)),
        ("terça, dia 5", "pt", date(2027, 1, 5)),
        ("Tuesday the 5th at 3pm", "en", date(2027, 1, 5)),
        ("monday 10 am", "en", date(2026, 12, 28)),
        ("a las 10 martes", "es", date(2026, 12, 29)),
        # In Portuguese, "segunda" is Monday and also "second"
        ("na segunda às 10h", "pt", date(2026, 12, 28)),
        ("quero visitar a segunda opção", "pt", None),
        ("quero visitar a segunda às 10h", "pt", None),
        ("segunda opção na quarta-feira", "pt", date(2026, 12, 30)),
        ("quinta avenida", "pt", None),
        # A number that counts something is not a day
        ("quero o de vista para o mar 2 quartos", "pt", None),
        ("check out 3 places", "en", None),
        ("may 3 people visit?", "en", None),
        ("I want to visit the 2 bedroom one", "en", None),
        ("I want to visit the 1st one", "en", None),
        ("the 2nd option please", "en", None),
        ("el 2 dormitorios", "es", None),
        ("is the gym open 24/7?", "en", None),
    ],
)
def test_reads_dates(message: str, language, expected: date | None) -> None:
    assert parse_date(message, TODAY, language) == expected


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("às 14h", time(14)),
        ("14h30", time(14, 30)),
        ("at 2pm", time(14)),
        ("10:30 am", time(10, 30)),
        ("at 3", time(15)),
        ("a las 10", time(10)),
        ("meio-dia", time(12)),
        ("noon", time(12)),
        ("tem 2 quartos?", None),
        ("dia 28", None),
        ("10 da manhã", time(10)),
        ("8 in the morning", time(8)),
        ("3 de la tarde", time(15)),
        ("8 da noite", time(20)),
        ("às 10 e meia", time(10, 30)),
        ("a las 3 y media", time(15, 30)),
        ("half past 3", time(15, 30)),
        ("12/29 at 3", time(15)),
        ("a portaria 24h libera às 11h?", time(11)),
        ("quero visitar as 2 casas", None),
        ("as 3 opções parecem boas", None),
        ("a las 3 opciones", None),
        ("we are looking at 5 places", None),
        # Hours in words, as people dictate them
        ("às duas da tarde", time(14)),
        ("as duas da tarde", time(14)),
        ("terça às três e meia", time(15, 30)),
        ("terca as dez", time(10)),
        ("amanhã às onze", time(11)),
        ("às dez da manhã, pode ser?", time(10)),
        ("pode ser às onze horas", time(11)),
        ("tomorrow at ten", time(10)),
        ("at two pm", time(14)),
        ("at 2 P.M.", time(14)),
        ("at ten a.m.", time(10)),
        ("à uma da tarde", time(13)),
        ("at three thirty on Monday", time(15, 30)),
        ("half past ten", time(10, 30)),
        ("Tuesday at ten in the morning", time(10)),
        ("ten o'clock works", time(10)),
        ("a las dos de la tarde", time(14)),
        ("el martes a las once", time(11)),
        ("a la una", time(13)),
        # The same words when they count something
        ("quero ver as duas", None),
        ("quero visitar as duas primeiras", None),
        ("gostei das duas opções", None),
        ("quero ver a primeira e as duas de baixo", None),
        ("leva uma hora até a praia?", None),
        ("três quartos", None),
        ("I like the two of them", None),
        ("can I look at one tomorrow?", None),
        ("can I visit at once?", None),
        ("at one of the buildings", None),
        ("quiero ver las dos", None),
    ],
)
def test_reads_times(message: str, expected: time | None) -> None:
    assert parse_time(message) == expected


def test_reads_periods() -> None:
    assert parse_period("amanhã de manhã") == (time(0), time(12))
    assert parse_period("in the afternoon") == (time(12), time(23, 59))
    assert parse_period("qualquer hora") is None
    assert parse_period("depois das duas") == (time(14), time(23, 59))
    assert parse_period("entre as duas e as quatro") == (time(14), time(16))
    assert parse_period("después de las dos") == (time(14), time(23, 59))


TUESDAY, WEDNESDAY = date(2026, 12, 29), date(2026, 12, 30)


@pytest.mark.parametrize(
    ("message", "language", "day", "at"),
    [
        ("não posso na terça às 10h", "pt", None, None),
        ("terça às 10h não consigo", "pt", None, None),
        ("não pode ser terça às 10h", "pt", None, None),
        ("qualquer dia menos terça", "pt", None, None),
        ("el martes a las 10 no puedo", "es", None, None),
        ("Tuesday at 10am doesn\u2019t work", "en", None, None),
        ("terça não dá, pode ser quarta às 14h?", "pt", WEDNESDAY, time(14)),
        ("terça não dá pode ser quarta às 14h", "pt", WEDNESDAY, time(14)),
        ("na terça não, quarta às 14h", "pt", WEDNESDAY, time(14)),
        ("não posso de manhã, só quarta às 14h", "pt", WEDNESDAY, time(14)),
        ("I can't do Tuesday at 10am, how about Wednesday at 2 p.m.?", "en", WEDNESDAY, time(14)),
        ("not Tuesday but Wednesday at 2pm", "en", WEDNESDAY, time(14)),
        ("el martes no, el miércoles a las 14h", "es", WEDNESDAY, time(14)),
        # From one day to another
        ("queria mudar de terça às 10h para quarta às 14h", "pt", WEDNESDAY, time(14)),
        ("can we change it from Tuesday to Wednesday at 2pm?", "en", WEDNESDAY, time(14)),
        ("quiero cambiar la visita del martes al miércoles a las 14h", "es", WEDNESDAY, time(14)),
        ("mudar das 10h para as 14h", "pt", None, time(14)),
        # Words that refuse nothing
        ("no sábado às 10h", "pt", date(2026, 12, 26), time(10)),
        ("terça às 10h, não é?", "pt", TUESDAY, time(10)),
        ("mais ou menos às 10h na terça", "pt", TUESDAY, time(10)),
        ("por que não terça às 10h?", "pt", TUESDAY, time(10)),
        ("posso passar aí terça às 10h para ver o apartamento?", "pt", TUESDAY, time(10)),
        ("no, Tuesday at 10am", "en", TUESDAY, time(10)),
        ("why not Tuesday at 10am?", "en", TUESDAY, time(10)),
        ("I want Tuesday at 10am", "en", TUESDAY, time(10)),
        ("posso passar no apartamento terça às 10h?", "pt", TUESDAY, time(10)),
        ("visita no prédio na quarta às 14h", "pt", WEDNESDAY, time(14)),
        ("terça às 10h ou, se não der, quarta às 14h", "pt", TUESDAY, time(10)),
        # A negative question is a polite proposal
        ("não pode ser terça às 10h?", "pt", TUESDAY, time(10)),
        ("can't we do Tuesday at 10am?", "en", TUESDAY, time(10)),
        ("¿no puede ser el martes a las 10?", "es", TUESDAY, time(10)),
    ],
)
def test_a_refused_day_is_not_the_day_of_the_visit(message, language, day, at) -> None:
    assert (parse_date(message, TODAY, language), parse_time(message)) == (day, at)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("terça a partir das 14h", (time(14), time(23, 59))),
        ("depois das 3", (time(15), time(23, 59))),
        ("after 2pm on Tuesday", (time(14), time(23, 59))),
        ("a partir de las 3 de la tarde", (time(15), time(23, 59))),
        ("antes do meio-dia", (time(0), time(12))),
        ("posso até as 11h", (time(0), time(11))),
        ("before 11am", (time(0), time(11))),
        ("entre 14h e 16h", (time(14), time(16))),
        ("das 9h às 11h30", (time(9), time(11, 30))),
        ("between 2 and 4 pm", (time(14), time(16))),
        ("terça das 10h em diante", (time(10), time(23, 59))),
        ("entre las 10 y las 12", (time(10), time(12))),
    ],
)
def test_a_limit_is_not_the_hour_of_the_visit(message: str, expected) -> None:
    assert parse_period(message) == expected
    assert parse_time(message) is None


@pytest.mark.parametrize(
    "message",
    [
        "uma das 3",
        "depois de 3 dias",
        "até 5 de janeiro",
        "de 2 a 4 pessoas",
        "até 3 mil",
        "das 2 casas",
    ],
)
def test_other_numbers_are_not_limits(message: str) -> None:
    assert parse_period(message) is None
    assert parse_time(message) is None
