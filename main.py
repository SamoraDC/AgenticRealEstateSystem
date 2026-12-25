"""Talk to the agents in the terminal: ``uv run python main.py --language pt``."""

import argparse
import asyncio
import logging
import sys

from app.data import DataSourceError
from app.nlu import LANGUAGES
from app.orchestration.service import ChatReply, ChatService
from app.services import open_services
from config import get_settings

_LEAVE = {"exit", "quit", "sair", "salir"}


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Talk to the rental agents in the terminal.")
    parser.add_argument("--language", choices=LANGUAGES, default="en")
    parser.add_argument(
        "--mode", choices=("mock", "real"), help="mock is the local catalogue, real is RentCast"
    )
    parser.add_argument("--trace", action="store_true", help="show how each answer was made")
    return parser.parse_args()


def _show(reply: ChatReply) -> None:
    for move in reply.handoffs:
        print(f"  [{move.source} -> {move.target}]")
    print(f"{reply.agent_name}: {reply.message.content}")
    for card in reply.results:
        home = card.listing
        price = f"$ {home.price:,}" if home.price else "price not informed"
        print(f"  {card.number}. {home.property_type}, {home.formatted_address}: {price}")
    if reply.suggestions:
        print(f"  ({' | '.join(reply.suggestions)})")


def _show_trace(chat: ChatService) -> None:
    trace = chat.traces.latest(1)[0]
    calls = [f"{call['model']} {call['error'] or 'ok'}" for call in trace["model_calls"]]
    tools = [f"{tool['name']}: {tool['result']}" for tool in trace["tool_calls"]]
    print(f"  route: {trace['route'].get('source')}, {trace['route'].get('detail')}")
    print(f"  models: {', '.join(calls) or 'none'}")
    print(f"  tools: {', '.join(tools) or 'none'}")
    print(f"  corrected: {', '.join(trace['guardrails']) or 'nothing'}")


async def _talk(arguments: argparse.Namespace) -> int:
    settings = get_settings()
    logging.basicConfig(level="ERROR")
    async with open_services(settings) as services:
        chat = services.chat
        try:
            mode = arguments.mode or settings.data_mode
            reply = await chat.start(mode=mode, language=arguments.language)
        except DataSourceError as error:
            print(error, file=sys.stderr)
            return 1
        if chat.chain.model is None:
            print("No model has a key in .env, so the answers are written by rules.")
        _show(reply)
        try:
            while (message := (await asyncio.to_thread(input, "> ")).strip()).lower() not in _LEAVE:
                if not message:
                    continue
                try:
                    _show(await chat.chat(reply.session_id, message))
                except DataSourceError as error:
                    print(error)
                    continue
                if arguments.trace:
                    _show_trace(chat)
        except (EOFError, KeyboardInterrupt):
            print()
        chat.end(reply.session_id)
    return 0


def main() -> None:
    """Run the terminal chat."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # old Windows consoles default to cp1252
    sys.exit(asyncio.run(_talk(_arguments())))


if __name__ == "__main__":
    main()
