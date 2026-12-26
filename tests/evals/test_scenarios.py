"""The rules must lead every conversation to the right outcome, but they must not pass for a model."""

import pytest
from pydantic_ai.exceptions import ModelAuthenticationError, ModelRateLimitError

from app.evals import SCENARIOS, Scenario, new_chat, play
from app.evals.__main__ import evaluate
from app.llm import ModelChain
from tests.support import Script, settings

BY_NAME = {scenario.name: scenario for scenario in SCENARIOS}
WRONG_KEY = ModelAuthenticationError("scripted", "Invalid API Key")


def one_model(script: Script) -> ModelChain:
    return ModelChain(settings(), models=[("groq:scripted", script.model)])


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda scenario: scenario.name)
async def test_scenario(scenario: Scenario) -> None:
    config = settings()
    report = await play(new_chat(config, ModelChain(config)), scenario)
    assert report.failures == []


async def test_a_limit_per_minute_is_waited_for() -> None:
    slow_down = ModelRateLimitError("scripted", "slow down", retry_after=0.05)
    script = Script(slow_down, slow_down, "O anúncio não informa o depósito caução.")
    report = await play(new_chat(settings(), one_model(script)), BY_NAME["pt_unknown_fact"])
    assert report.failures == []
    assert (report.model_calls, report.refused_calls, report.answered_by_rules) == (1, 2, 0)
    assert report.seconds < 0.1, "the wait says nothing about the model"


async def test_the_rules_do_not_pass_for_the_model() -> None:
    script = Script(WRONG_KEY)
    report = await play(new_chat(settings(), one_model(script)), BY_NAME["pt_search_to_visit"])
    assert len(report.failures) == 1
    assert "Invalid API Key" in report.failures[0]
    assert len(script.requests) == 1, "the rest of the conversation would say nothing"


async def test_an_answer_refused_twice_is_a_failure() -> None:
    script = Script("O depósito é US$ 9.999.", "O depósito é US$ 9.999.")
    report = await play(new_chat(settings(), one_model(script)), BY_NAME["pt_unknown_fact"])
    assert "amount" in report.failures[0]


async def test_a_wrong_key_is_told_at_once(capsys) -> None:
    script = Script(WRONG_KEY)
    assert not await evaluate("groq:scripted", one_model(script), only=None, pause=0)
    said = capsys.readouterr().out
    assert "the provider refused the key" in said
    assert f"0 of {len(SCENARIOS)} passed" in said
    assert len(script.requests) == 1
