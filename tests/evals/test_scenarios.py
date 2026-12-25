"""The rules must lead every conversation to the right outcome, with no model at all."""

import pytest

from app.evals import SCENARIOS, Scenario, new_chat, play
from app.llm import ModelChain
from tests.support import settings


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda scenario: scenario.name)
async def test_scenario(scenario: Scenario) -> None:
    config = settings()
    report = await play(new_chat(config, ModelChain(config)), scenario)
    assert report.failures == []
