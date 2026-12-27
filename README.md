# Agentic Real Estate System

Three agents help people rent a home in the United States, in a single conversation. Alex searches
listings, Emma explains one of them and Mike prepares the visit. The customer writes in plain
English and never has to choose who to talk to.

It works on a problem that costs leasing offices money: people ask about a home, and nobody is there
to answer. [Propmodo](https://propmodo.com/what-the-research-on-lead-conversion-tells-us-about-ais-role-in-leasing/),
a real estate publication, reports that nearly half of the calls to leasing offices go unanswered,
and that the chance of converting a lead falls by 65 to 80 percent after the first hour. Here the
answer comes in about a second at any time of the day, what the person wants becomes a search, and
the conversation ends in a visit request with a day, a time and contact details.

The project is designed around free model plans. A message usually costs one or two model calls,
several providers take turns as their quotas end, and when none is available the agents keep
working with rules. Without any key you can already search the demo catalog, ask about a listing
and request a visit.

It is built with LangGraph (the graph), PydanticAI (the agents and their tools), FastAPI, SQLite
and React.

## Quick start

The only requirement is [uv](https://docs.astral.sh/uv/), which also installs Python.

```bash
git clone https://github.com/SamoraDC/AgenticRealEstateSystem.git
cd AgenticRealEstateSystem
uv sync
cp .env.example .env            # optional: fill in the keys you have
uv run python api_server.py
```

Open http://localhost:8000. The compiled interface is part of the repository, so Node is only
needed to change it. On Linux, macOS and WSL, `bash scripts/setup.sh` runs the same steps and
installs uv if it is missing.

There is also a chat in the terminal, which can show how each answer was made:

```bash
uv run python main.py --trace
```

## Free models

Every provider below has a plan without cost. The application tries them in the order of the table
and skips the ones without a key. A model that refuses a request rests for the time the provider
asks, or until its daily reset, and the next one answers in the same turn.

| Order | Provider and key | Model | Free plan, checked in December 2026 |
|---|---|---|---|
| 1, 3, 4 | [Groq](https://console.groq.com/keys) | gpt-oss-120b, qwen3.8-27b, gpt-oss-20b | [10 requests a minute, 100 a day and 200 thousand tokens a day](https://console.groq.com/docs/rate-limits), for each model |
| 2 | [Google AI Studio](https://aistudio.google.com/apikey) | gemini-3.5-flash-lite | [No cost](https://aistudio.google.com/docs/pricing). The [limits](https://aistudio.google.com/docs/rate-limits) appear only in AI Studio, for each project |
| 5 | [Cloudflare Workers AI](https://dash.cloudflare.com) | glm-4.7-flash | [10 thousand neurons a day](https://developers.cloudflare.com/workers-ai/platform/pricing/), which means a few hundred requests |
| 6 | [OpenRouter](https://openrouter.ai/settings/keys) | the free model available | [50 requests a day, or 1,000 after buying 10 credits once](https://openrouter.ai/docs/api-reference/limits) |
| 7 | [NVIDIA](https://build.nvidia.com/models) | gpt-oss-120b | [Only for prototypes, research and tests](https://docs.api.nvidia.com/nim/docs/product) |
| 8 | [Ollama](https://ollama.com/library/gemma4), on your computer | gemma4:e2b | No quota and no key |

One key from Groq and one from Google are a good start. `LLM_CHAIN` replaces the order, and
`/api/health` tells which model answers next. These plans change often, so trust the links more
than the table.

After you add the keys, play one conversation with each model. It goes from a search to a visit and
says, in the words of the provider, why a model did not answer:

```bash
uv run python -m app.evals --only search_to_visit --pause 5
```

Free plans have another price. Google
[uses their content to improve its products](https://aistudio.google.com/docs/pricing), and on
OpenRouter [each provider has its own policy](https://openrouter.ai/docs/guides/privacy/logging),
which you can restrict in your account. For this reason email addresses, phone and card numbers
are removed from a message before it is stored or sent.

## How it works

```mermaid
flowchart LR
    C[Customer] --> R{Router}
    R --> T
    subgraph T[Agents, who can pass the message to each other]
        direction TB
        A[Alex searches] <--> E[Emma explains]
        E <--> M[Mike prepares visits]
    end
    T <--> S[(Shared state)]
    T --> G[Guardrails]
    G --> D[Answer]
```

The agents never tell each other facts. They share a typed state that keeps references: the
filters in use, the numbers of the results on screen, the chosen listing and the visit draft.
Whoever acts next reads the facts again from the source, so a price cannot change on the way from
one agent to another.

The router is code, not a model. A click says what the customer wants, rules recognize requests
that leave no doubt ("I want to visit option 2"), and otherwise the current agent stays and may
pass the message to a colleague. Each agent receives only the facts that its job needs, and code
checks the answer before the customer sees it: amounts that nobody gave, results announced without
a search, visits announced as confirmed, comments on safety that US housing rules forbid.

The reasons behind these choices, and what was left out, are in
[docs/architecture](docs/architecture/README.md).

## Listings

`DATA_MODE=mock` uses a catalog with 223 fictitious homes in the Miami area. `DATA_MODE=real`
uses [RentCast](https://www.rentcast.io/api), which covers the whole United States. Its free plan
has 50 requests a month and charges for each extra one, so the application counts the requests,
stops at `RENTCAST_MONTHLY_LIMIT` and answers narrower searches from what it already downloaded.
More in [app/data](app/data/README.md).

A visit request is saved, not sent. The customer can follow or cancel it, but nothing tells the
listing office yet. That connection is the first thing to build before real customers use this.

## API

| Request | Purpose |
|---|---|
| `GET /api/health` | Sources, models in use and RentCast quota |
| `GET /api/properties/search` | Listings, with the same filters that Alex uses |
| `GET /api/properties/{id}` | One listing |
| `GET /api/appointments/available-slots` | Free hours of a listing on a day |
| `POST /api/appointments` | Request a visit |
| `GET`, `DELETE /api/appointments/{id}` | Follow or cancel a visit |
| `POST /api/agent/session/start` | Open a conversation |
| `POST /api/agent/chat` | Send a message |
| `GET /api/agent/session/{id}/history` | Reopen a conversation |
| `POST /api/agent/session/end` | Forget a conversation |

The full reference is at http://localhost:8000/api/docs. The dashboard at
http://localhost:8000/dashboard shows the path of the latest messages: who answered and why, which
model was called, the tools, the tokens and what the guardrails corrected. It keeps no text of the
conversations.

## Tests and evaluation

```bash
uv run pytest                                             # no key and no network needed
uv run ruff check . && uv run mypy app config api_server.py start_server.py main.py
uv run python -m app.evals --rules                        # conversations answered by the rules
uv run python -m app.evals --model groq:openai/gpt-oss-120b --only search
```

The tests replace the models with scripts, so they check the harness and not the intelligence of a
model. For that there is `app.evals`: whole conversations judged by their outcome (were the filters
right, was the right listing chosen, was the visit left ready), never by the words of the answer. An answer written by the rules counts as a failure of the model. Run it with
your keys before you change the order of the models or the instructions of an agent. It respects the
limits per minute, so the twelve conversations take about ten minutes.

## Development

```bash
uv run python start_server.py                       # API, restarts when a file changes
cd frontend && npm install && npm run dev           # interface at http://localhost:3000
npm run build                                       # updates frontend/dist, served by the API
```

The interface needs Node 20.19 or later in version 20, or 22.12 and later.

```text
app/
  agents/          instructions, tools, context and guardrails of Alex, Emma and Mike
  orchestration/   router, graph, shared state, sessions and traces
  llm/             free providers, their order and their rests
  nlu/             dates, filters and intents read without a model
  offline/         answers written by rules when no model is available
  tools/           search, visits and handoffs, used by models and by rules
  data/            catalog, RentCast, visits and SQLite
  texts/           sentences written by code, and labels shared with the interface
  api/             routes, errors, limits and dashboard
  evals/           scenarios and the runner
config/            settings read from .env
frontend/          React interface
tests/             the same folders as app/
```

## Before you publish it

- The dashboard has no login. Set `DASHBOARD_ENABLED=false`.
- The server listens only to your own computer. To publish it, put a proxy with HTTPS in front.
- Limits per client, locks and the rests of the models live in memory. Run a single worker, or
  move them to a shared store first.
- Contact details of the visits are stored in `data/app.db`. Protect and back up this file.

## License

MIT. See [LICENSE](LICENSE).
