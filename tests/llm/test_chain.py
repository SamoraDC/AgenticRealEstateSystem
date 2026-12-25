"""The chain over real HTTP, against a local server that imitates the providers."""

import json
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from app.data import Database, LocalCatalogue, VisitBook
from app.llm import OFFLINE, ModelChain, providers
from app.orchestration.service import ChatService
from tests.support import NOW, settings


class Provider:
    """An OpenAI-compatible server. ``failures`` maps a path prefix to what it answers."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, dict[str, str], dict[str, Any]]] = []
        self.failures: dict[str, tuple[int, dict[str, str]]] = {}
        self.delay: dict[str, float] = {}
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args: Any) -> None:
                """Keep the test output clean."""

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                headers = {key.lower(): value for key, value in self.headers.items()}
                owner.requests.append((self.path, headers, body))
                place = self.path.split("/")[1]
                time.sleep(owner.delay.get(place, 0))
                status, extra = owner.failures.get(place, (200, {}))
                answer = owner.answer(body) if status == 200 else {"error": {"message": "no"}}
                raw = json.dumps(answer).encode()
                self.send_response(status)
                for key, value in ({"content-type": "application/json"} | extra).items():
                    self.send_header(key, value)
                self.send_header("content-length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    @staticmethod
    def answer(body: dict[str, Any]) -> dict[str, Any]:
        if body["messages"][-1]["role"] == "tool":
            message = {"role": "assistant", "content": "Encontrei opções para você em Brickell."}
        else:
            function = {"name": "search_properties", "arguments": '{"city": "Brickell"}'}
            call = {"id": "call_1", "type": "function", "function": function}
            message = {"role": "assistant", "content": None, "tool_calls": [call]}
        return {
            "id": "x",
            "object": "chat.completion",
            "created": 1,
            "model": body["model"],
            "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1500, "completion_tokens": 20, "total_tokens": 1520},
        }

    def paths(self) -> list[str]:
        return [path for path, _, _ in self.requests]


@pytest.fixture
def provider(monkeypatch) -> Iterator[Provider]:
    fake = Provider()
    threading.Thread(target=fake.server.serve_forever, daemon=True).start()
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("GROQ_BASE_URL", f"{fake.url}/groq")
    monkeypatch.setattr(providers, "_NVIDIA_URL", f"{fake.url}/nvidia/v1")
    yield fake
    fake.server.shutdown()


async def ask(**values: Any):
    config = settings(
        groq_api_key="groq-key",
        nvidia_api_key="nvidia-key",
        llm_chain="groq:openai/gpt-oss-120b,nvidia:openai/gpt-oss-120b",
        **values,
    )
    database = Database(":memory:")
    chain = ModelChain(config)
    chat = ChatService(
        config,
        database,
        {"mock": LocalCatalogue()},
        VisitBook(config, database, clock=lambda: NOW),
        chain,
    )
    await chain.open()
    try:
        reply = await chat.start(mode="mock", language="pt")
        reply = await chat.chat(reply.session_id, "apartamentos em Brickell")
        return reply, chat
    finally:
        await chain.close()


async def test_sends_small_and_deterministic_requests(provider) -> None:
    reply, _ = await ask()
    assert reply.answered_by == "model"
    path, headers, body = provider.requests[0]
    assert path == "/groq/openai/v1/chat/completions"
    assert headers["authorization"] == "Bearer groq-key"
    assert body["temperature"] == 0.2
    assert body["max_tokens"] == 1024
    assert body["reasoning_effort"] == "low"
    assert [message["role"] for message in body["messages"]] == ["system", "system", "user"]
    size = len(json.dumps(body)) / 4
    assert size < 2500, "a request must fit several times in the 8,000 tokens a minute of Groq"


async def test_nothing_about_the_project_is_sent(provider) -> None:
    await ask()
    for _, headers, _ in provider.requests:
        assert not {"http-referer", "x-title", "referer"} & headers.keys()


async def test_moves_on_without_repeating_a_refused_request(provider) -> None:
    provider.failures["groq"] = (429, {"retry-after": "40"})
    reply, chat = await ask()
    assert reply.answered_by == "model"
    assert [path.split("/")[1] for path in provider.paths()] == ["groq", "nvidia", "nvidia"]
    groq = chat.chain.board.snapshot()[0]
    assert groq["reason"] == "rate limit reached"
    assert 35 <= groq["resting_seconds"] <= 40
    assert chat.chain.status()["next"] == "nvidia:openai/gpt-oss-120b"


async def test_a_slow_provider_loses_its_turn(provider) -> None:
    provider.delay["groq"] = 1
    reply, chat = await ask(llm_timeout_seconds=0.2)
    assert reply.answered_by == "model"
    calls = chat.traces.latest(1)[0]["model_calls"]
    assert calls[0]["error"] == "ModelRequestTimeout"
    assert calls[1]["model"].startswith("nvidia")


async def test_the_rules_answer_when_everyone_refuses(provider) -> None:
    provider.failures |= {"groq": (401, {}), "nvidia": (503, {})}
    reply, chat = await ask()
    assert reply.answered_by == "rules"
    assert reply.results
    assert chat.chain.status()["next"] == OFFLINE


def test_only_configured_providers_take_part() -> None:
    assert ModelChain(settings()).model is None
    assert ModelChain(settings()).status() == {"configured": [], "next": OFFLINE}
    chain = ModelChain(settings(groq_api_key="k", google_api_key="your_google_key"))
    assert chain.configured == [
        "groq:openai/gpt-oss-120b",
        "groq:qwen/qwen3.8-27b",
        "groq:openai/gpt-oss-20b",
    ]


def test_every_default_model_can_be_built() -> None:
    config = settings(
        groq_api_key="k",
        google_api_key="k",
        openrouter_api_key="k",
        cloudflare_api_token="k",
        cloudflare_account_id="a",
        nvidia_api_key="k",
        ollama_base_url="http://localhost:11434",
    )
    assert ModelChain(config).configured == [*providers.DEFAULT_CHAIN, "ollama:gemma4:e2b"]


def test_a_wrong_chain_is_explained() -> None:
    with pytest.raises(ValueError, match="Use provider:model"):
        ModelChain(settings(llm_chain="gpt-5", groq_api_key="k"))
