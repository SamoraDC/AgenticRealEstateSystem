"""Runs the scenarios against real models: ``uv run python -m app.evals --help``."""

import argparse
import asyncio
import sys

from app.llm import ModelChain
from config import get_settings

from .runner import Report, new_chat, play
from .scenarios import SCENARIOS


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate the agents with real models.")
    parser.add_argument(
        "--model",
        action="append",
        help="provider:model to evaluate alone. Repeat for several. Default: each configured one",
    )
    parser.add_argument("--only", help="run only the scenarios whose name contains this text")
    parser.add_argument(
        "--pause",
        type=float,
        default=20,
        help="seconds before each message, to respect the limits per minute (default: 20)",
    )
    parser.add_argument("--rules", action="store_true", help="evaluate the rules, with no model")
    return parser.parse_args()


async def _evaluate(name: str, chain: ModelChain, only: str | None, pause: float) -> bool:
    chat = new_chat(get_settings(), chain)
    print(f"\n{name}")
    print(f"{'scenario':38} {'result':8} {'calls':>5} {'tokens':>7} {'seconds':>8}")
    reports: list[Report] = []
    await chain.open()
    try:
        for scenario in SCENARIOS:
            if only and only not in scenario.name:
                continue
            report = await play(chat, scenario, pause)
            reports.append(report)
            result = "failed" if report.failures else "ok"
            print(
                f"{report.name:38} {result:8} {report.model_calls:5} "
                f"{report.tokens:7} {report.seconds:8.1f}"
            )
            for failure in report.failures:
                print(f"    {failure}")
    finally:
        await chain.close()
    passed = sum(not report.failures for report in reports)
    print(
        f"{passed} of {len(reports)} passed, {sum(r.model_calls for r in reports)} model calls, "
        f"{sum(r.answered_by_rules for r in reports)} answers written by the rules, "
        f"{sum(r.guardrails for r in reports)} answers corrected by the guardrails"
    )
    return passed == len(reports)


async def _main() -> int:
    arguments, settings = _arguments(), get_settings()
    if arguments.rules:
        chain = ModelChain(settings, models=[])
        return 0 if await _evaluate("rules", chain, arguments.only, 0) else 1
    models = arguments.model or ModelChain(settings).configured
    if not models:
        print("No model is configured. Add a free key to .env, or use --rules.")
        return 2
    good = True
    for model in models:
        chain = ModelChain(settings.model_copy(update={"llm_chain": [model]}))
        if not chain.configured:
            print(f"\n{model}: its provider has no key in .env")
            good = False
            continue
        good &= await _evaluate(model, chain, arguments.only, arguments.pause)
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(_main()))
