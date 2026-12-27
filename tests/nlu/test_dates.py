"""Dates and times read from sentences. Today is Friday, December 25, 2026."""

from datetime import date, time

import pytest

from app.nlu import parse_date, parse_offer, parse_period, parse_time

TODAY = date(2026, 12, 25)
MONDAY, TUESDAY, WEDNESDAY = (date(2026, 12, day) for day in (28, 29, 30))


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("today", date(2026, 12, 25)),
        ("tomorrow morning", date(2026, 12, 26)),
        ("in the morning", None),
        ("the day after tomorrow", date(2026, 12, 27)),
        ("Tuesday at 2pm", date(2026, 12, 29)),
        ("next monday", date(2026, 12, 28)),
        ("friday", date(2027, 1, 1)),
        ("Thu or Fri", date(2026, 12, 31)),
        ("Wednesday at 10am or Tuesday at 2pm", date(2026, 12, 30)),
        ("12/29 at 10:30", date(2026, 12, 29)),
        ("12/29 at 3", date(2026, 12, 29)),
        ("1/5", date(2027, 1, 5)),
        ("1/5/27", date(2027, 1, 5)),
        ("29/12", date(2026, 12, 29)),
        ("2/31", None),
        ("2027-01-04", date(2027, 1, 4)),
        ("January 5th", date(2027, 1, 5)),
        ("the 5th of January", date(2027, 1, 5)),
        ("28 December", date(2026, 12, 28)),
        ("15 Mar", date(2027, 3, 15)),
        ("Mar 5", date(2027, 3, 5)),
        ("the 28th", date(2026, 12, 28)),
        ("on the 3rd", date(2027, 1, 3)),
        ("on the 3", date(2027, 1, 3)),
        ("May I visit on monday?", date(2026, 12, 28)),
        # The day of the month says more than the weekday
        ("Tuesday 29", date(2026, 12, 29)),
        ("Tuesday, 5", date(2027, 1, 5)),
        ("Tuesday the 5th at 3pm", date(2027, 1, 5)),
        ("monday 10 am", date(2026, 12, 28)),
        ("Monday 10 in the morning", date(2026, 12, 28)),
        ("at 10 on Tuesday", date(2026, 12, 29)),
        # A number that counts something is not a day
        ("does it have 2 bedrooms?", None),
        ("check out 3 places", None),
        ("may 3 people visit?", None),
        ("I want to visit the 2 bedroom one", None),
        ("I want to visit the 1st one", None),
        ("the 2nd option please", None),
        ("the 2nd cheapest", None),
        ("is it on the 3rd floor?", None),
        ("is the gym open 24/7?", None),
        # Days counted from today, and the week after this one
        ("this afternoon", TODAY),
        ("tonight at 7", TODAY),
        ("in two days at 11am", date(2026, 12, 27)),
        ("in a week", date(2027, 1, 1)),
        ("a week from Monday at 1pm", date(2027, 1, 4)),
        ("Wednesday next week", date(2026, 12, 30)),
        # Words that only look like a day
        ("does it get sun in the afternoon?", None),
        ("quiet, if possible", None),
    ],
)
def test_reads_dates(message: str, expected: date | None) -> None:
    assert parse_date(message, TODAY) == expected


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("at 2pm", time(14)),
        ("at 14:30", time(14, 30)),
        ("10:30 am", time(10, 30)),
        ("at 3", time(15)),
        ("at 10", time(10)),
        ("noon", time(12)),
        ("midday works", time(12)),
        ("8 in the morning", time(8)),
        ("3 in the afternoon", time(15)),
        ("8 at night", time(20)),
        ("half past 3", time(15, 30)),
        ("12/29 at 3", time(15)),
        ("is there a 24h doorman at 11?", time(11)),
        ("does it have 2 bedrooms?", None),
        ("on the 28th", None),
        ("I want to look at 2 houses", None),
        ("we are looking at 5 places", None),
        ("do you need 24 hours of notice?", None),
        ("is it at 3 thousand now?", None),
        # Hours in words, as people dictate them
        ("tomorrow at ten", time(10)),
        ("at two pm", time(14)),
        ("at 2 P.M.", time(14)),
        ("at ten a.m.", time(10)),
        ("at ten, if possible", time(10)),
        ("at three thirty on Monday", time(15, 30)),
        ("half past ten", time(10, 30)),
        ("Tuesday at ten in the morning", time(10)),
        ("Tuesday around 2", time(14)),
        ("Monday 10ish", time(10)),
        ("two in the afternoon", time(14)),
        ("ten o'clock works", time(10)),
        # The same words when they count something
        ("I like the two of them", None),
        ("I want to see the two on top", None),
        ("can I look at one tomorrow?", None),
        ("can I visit at once?", None),
        ("at one of the buildings", None),
        ("is it one hour from the beach?", None),
        ("three bedrooms", None),
    ],
)
def test_reads_times(message: str, expected: time | None) -> None:
    assert parse_time(message) == expected


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (
            "Sure, here are a few open slots on Tuesday morning (December 29): 9:00\u202fAM, "
            "10:00\u202fAM, or 11:00\u202fAM. Which time works best for you?",
            [(TUESDAY, 9), (TUESDAY, 10), (TUESDAY, 11)],
        ),
        (
            "Would you prefer Monday 12/28 at 10:00 AM, Tuesday 12/29 at 2:00 PM, or Wednesday "
            "12/30 at 11:00 AM?",
            [(MONDAY, 10), (TUESDAY, 14), (WEDNESDAY, 11)],
        ),
        (
            "Here are three free slots:\n- Monday, 12/28: 9:00 AM\n- Tuesday, 12/29: 3:00 PM",
            [(MONDAY, 9), (TUESDAY, 15)],
        ),
        (
            "At 2:00 PM the next available days are Monday (12/28) and Wednesday (12/30).",
            [(MONDAY, 14), (WEDNESDAY, 14)],
        ),
        ("All have openings from 9:00 AM to 5:00 PM on Monday and Tuesday.", []),
        ("Which day and time work for you?", []),
        ("9:00 AM or 10:00 AM?", []),
    ],
)
def test_reads_what_an_answer_offers(answer: str, expected) -> None:
    assert parse_offer(answer, TODAY) == [(day, time(hour)) for day, hour in expected]


def test_next_week_is_the_one_after_this_one() -> None:
    monday = date(2026, 12, 28)
    assert parse_date("Wednesday", monday) == date(2026, 12, 30)
    assert parse_date("Wednesday next week", monday) == date(2027, 1, 6)


def test_reads_periods() -> None:
    assert parse_period("tomorrow morning") == (time(0), time(12))
    assert parse_period("in the afternoon") == (time(12), time(23, 59))
    assert parse_period("Wednesday evening") == (time(17), time(23, 59))
    assert parse_period("any time") is None
    assert parse_period("Good morning! Can I visit on Monday?") is None
    assert parse_period("after two") == (time(14), time(23, 59))
    assert parse_period("between two and four") == (time(14), time(16))


@pytest.mark.parametrize(
    ("message", "day", "at"),
    [
        ("I can't on Tuesday at 10am", None, None),
        ("Tuesday at 10am doesn\u2019t work", None, None),
        ("Tuesday at 10am is not possible", None, None),
        ("I'm busy on Tuesday at 10am", None, None),
        ("any day except Tuesday", None, None),
        ("no Tuesdays", None, None),
        ("Tuesday doesn't work, can it be Wednesday at 2pm?", WEDNESDAY, time(14)),
        ("Tuesday doesn't work can we do Wednesday at 2pm", WEDNESDAY, time(14)),
        ("not Tuesday, Wednesday at 2pm", WEDNESDAY, time(14)),
        ("not Tuesday but Wednesday at 2pm", WEDNESDAY, time(14)),
        ("I can't in the morning, only Wednesday at 2pm", WEDNESDAY, time(14)),
        ("I can't do Tuesday at 10am, how about Wednesday at 2 p.m.?", WEDNESDAY, time(14)),
        # From one day to another
        ("move it from Tuesday at 10am to Wednesday at 2pm", WEDNESDAY, time(14)),
        ("can we change it from Tuesday to Wednesday at 2pm?", WEDNESDAY, time(14)),
        ("reschedule my visit to Wednesday at 2pm", WEDNESDAY, time(14)),
        ("change from 10am to 2pm", None, time(14)),
        # Words that refuse nothing
        ("no, Tuesday at 10am", TUESDAY, time(10)),
        ("no problem, Tuesday at 10am", TUESDAY, time(10)),
        ("Tuesday at 10am, isn't it?", TUESDAY, time(10)),
        ("why not Tuesday at 10am?", TUESDAY, time(10)),
        ("I want Tuesday at 10am", TUESDAY, time(10)),
        ("more or less at 10am on Tuesday", TUESDAY, time(10)),
        ("can I stop by Tuesday at 10am to see the apartment?", TUESDAY, time(10)),
        ("Tuesday at 10am or, if that's not possible, Wednesday at 2pm", TUESDAY, time(10)),
        # A negative question is a polite proposal
        ("can't it be Tuesday at 10am?", TUESDAY, time(10)),
        ("can't we do Tuesday at 10am?", TUESDAY, time(10)),
    ],
)
def test_a_refused_day_is_not_the_day_of_the_visit(message, day, at) -> None:
    assert (parse_date(message, TODAY), parse_time(message)) == (day, at)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Tuesday after 2pm", (time(14), time(23, 59))),
        ("after 2pm on Tuesday", (time(14), time(23, 59))),
        ("after 3", (time(15), time(23, 59))),
        ("after 3 on Tuesday", (time(15), time(23, 59))),
        ("from 3 in the afternoon", (time(15), time(23, 59))),
        ("Tuesday from 10am onwards", (time(10), time(23, 59))),
        ("10am or later", (time(10), time(23, 59))),
        ("before noon", (time(0), time(12))),
        ("before 11am", (time(0), time(11))),
        ("Tuesday, no later than 3pm", (time(0), time(15))),
        ("I have to leave by 3pm", (time(0), time(15))),
        ("no earlier than 2pm", (time(14), time(23, 59))),
        ("I can until 11am", (time(0), time(11))),
        ("between 2pm and 4pm", (time(14), time(16))),
        ("between 2 and 4 pm", (time(14), time(16))),
        ("between 10 and 12", (time(10), time(12))),
        ("from 9am to 11:30am", (time(9), time(11, 30))),
    ],
)
def test_a_limit_is_not_the_hour_of_the_visit(message: str, expected) -> None:
    assert parse_period(message) == expected
    assert parse_time(message) is None


@pytest.mark.parametrize(
    "message",
    [
        "one of the 3",
        "after 3 days",
        "after 2 or 3 days",
        "until 5 January",
        "before 12/29",
        "from 2 to 4 people",
        "between 2 and 3 thousand",
        "up to 3 thousand",
        "of the 2 houses",
    ],
)
def test_other_numbers_are_not_limits(message: str) -> None:
    assert parse_period(message) is None
    assert parse_time(message) is None
