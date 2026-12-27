"""The terminal chat, from the first question to a visit form."""

import argparse

import main
from tests.support import settings


async def test_talks_in_the_terminal(monkeypatch, capsys, tmp_path) -> None:
    lines = iter(["2 bedrooms in Brickell", "", "tell me about option 2", "quit"])
    monkeypatch.setattr("builtins.input", lambda _: next(lines))
    monkeypatch.setattr(main, "get_settings", lambda: settings(database_path=tmp_path / "app.db"))
    arguments = argparse.Namespace(mode=None, trace=True)
    assert await main._talk(arguments) == 0
    shown = capsys.readouterr().out
    assert "written by rules" in shown
    assert "  2. " in shown
    assert "Emma: " in shown
    assert "route: rule, result 2" in shown


async def test_says_what_is_missing_for_live_listings(monkeypatch, capsys, tmp_path) -> None:
    monkeypatch.setattr(main, "get_settings", lambda: settings(database_path=tmp_path / "app.db"))
    arguments = argparse.Namespace(mode="real", trace=False)
    assert await main._talk(arguments) == 1
    assert "RENTCAST_API_KEY" in capsys.readouterr().err
