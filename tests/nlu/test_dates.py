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
    ],
)
def test_reads_times(message: str, expected: time | None) -> None:
    assert parse_time(message) == expected


def test_reads_periods() -> None:
    assert parse_period("amanhã de manhã") == (time(0), time(12))
    assert parse_period("in the afternoon") == (time(12), time(23, 59))
    assert parse_period("qualquer hora") is None
