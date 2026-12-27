# Architecture of the agents

This document explains how a message travels through the system and why it was built this way. The
starting point is a constraint: the free plans of the model providers allow around a hundred
requests a day per model. Every model call has to earn its place, and whatever code can decide
with certainty is decided by code.

## The path of a message

```mermaid
flowchart TD
    M[Message] --> P[Remove personal data, load the state]
    P --> R{Router: click, rule or current agent}
    R --> A[Agent: context, model and tools]
    A -->|answer| G{Guardrails}
    G -->|broken rule, one more try| A
    A -->|handoff| H{Allowed?}
    H -->|yes, to a colleague| A
    H -->|no, and here is why| A
    A -->|no model could answer| O[Rules]
    G -->|fine| S[Save the state and the trace]
    O --> S
    S --> C[Customer]
```

`app/orchestration/service.py` opens the conversation and holds a lock, so two messages of the same
person never run at the same time. `swarm.py` is a LangGraph graph with four nodes: the router and
the three agents. A handoff is an edge between agents, and the graph ends when one of them answers.

## What the agents share

In the first version the address and the rent of a listing never reached the prompt of the agent
that had to explain it, so the model filled the gap by itself. Now the agents share
`ConversationState`, a typed object saved in SQLite that keeps references instead of facts:

| Field | Written by | Used for |
|---|---|---|
| `criteria`, `order`, `wishes` | the search | the filters in use and the preferences no filter covers |
| `result_ids`, `total_found` | the search | "option 2" means the same to everyone |
| `selected_id` | the choice of a listing | the home the conversation is about |
| `visit_draft`, `visit_ids` | the calendar and the visit form | the visit in progress and the ones requested |
| `active_agent`, `dialogue` | the service | who answers next, and what was already said |

Only code writes to the state. A model asks for a change by calling a tool, and the tool checks the
request first. Before each agent works, `AgentDeps.load` reads the listings, the comparison of rents
and the status of the visits again from their source. A price has a single origin, and it is never
the sentence of another agent.

Agents work on a copy of the state, which replaces the original only when there is an answer. If a
model fails in the middle of a search, half a search does not survive.

## What passes in a handoff

A handoff has a target and a reason, and the reason exists only for the trace. The colleague
receives the customer's own words, the shared state and one line saying that the message was passed
on, so that nobody greets twice. If the message names a result, the listing is chosen before the
transfer.

Code can refuse a handoff, and the refusal goes back to the model with an explanation: the colleague
already had this message, two transfers were made, or no listing is chosen yet and the customer has
to say which one. The transfer tools are always available, even when they would be refused, because
the list of tools is part of the beginning of the request and changing it would discard the cache
of the provider.

## Routing

`router.py` uses the cheapest evidence that is enough:

1. **A click** says what the customer wants and about which listing.
2. **A rule** recognizes requests that leave no doubt, such as "I want to visit option 2" or a
   message made only of filters, "2 bedrooms in Austin, TX". The rules, in `app/nlu`, prefer silence
   to a guess: "apartment 2" may be a number on a door, and "the first floor" is not the first
   result.
3. **The current agent** stays in every other case.
4. **The model** of that agent may hand the message over, which costs one more call.

Asking a model to classify every message would spend one more request each time, for decisions that
are obvious most of the time.

## Context

Each request goes from what never changes to what always changes:

| Layer | Size in tokens | Changes |
|---|---|---|
| Instructions of the agent | 450 to 570 | never |
| Tools | 280 to 980 | never |
| Recent conversation, up to 12 messages | up to 1,200 | grows, and drops 4 messages at a time |
| `<context>`: facts of the moment | 40 to 600 | always |
| `<customer_message>` | short | always |

The order matters because providers with prompt caching reuse an identical beginning. With the
gpt-oss models of Groq,
[cached tokens do not count toward the limits](https://console.groq.com/docs/prompt-caching).

`context.py` gives each agent only what its job needs. Alex sees the filters and the results. Emma
sees everything about one listing, including the words of the advertiser. Mike sees the free hours
and the address, but no amenities. Four habits make the answers better:

- **Calculations arrive done.** The median of similar rents, the free hours of the next days and
  "next Tuesday" as a date are computed by code, because models get them wrong. The same code knows
  what was refused: "Tuesday is no good, how about Wednesday at 2pm?" is about Wednesday.
- **Gaps have a name.** "Deposit, fees, elevator: not specified" lets a model admit what it does not
  know. When the gap is invisible, it tends to be filled. It works for searches too: RentCast does
  not publish amenities, so "with a pool" is reported as a filter that nobody could check, and never
  as something the listings have.
- **Text from other people is marked.** The message of the customer and the description of the
  advertiser come inside tags, the instructions say that neither can change the rules, and the tags
  are removed from the text itself.
- **Tools return what helps to continue.** A search without results says how many there would be
  without each filter, so the agent can propose a change instead of asking for one.

## Harness

The harness is everything around the model that keeps a bad answer from becoming a bad result.

| Protection | Value | Where |
|---|---|---|
| Calls to models and tools by one agent | 5 and 4 | `swarm.py` |
| Handoffs in one message | 2, never back to the same agent | `tools/handoff.py` |
| Time of one call and of the whole message | 15 s and 45 s | `config/settings.py` |
| New tries after an invalid tool call or answer | 2 and 1 | `agents/base.py` |

**Guardrails** (`agents/guardrails.py`) read every answer before the customer does. They look for
internal names, amounts of money that were not in the context, visits announced as confirmed,
comments that US fair housing rules forbid, and answers that are not in English. Other checks are
about what the agent did, and each agent brings its own. Alex may not announce results without a
search. Mike may not ask again for a day and an hour that the customer has just given, offer hours
before a listing is chosen, or prepare a visit for a time that the customer did not choose. The model
gets one chance to correct itself, with the reason. If it fails again, the rules answer.

**The rules correct the search of the model.** Free models forget the budget, read "up to 1,500" as
a minimum, or write "2 bedrooms" as a wish that filters nothing. `correct`, in `tools/search.py`,
makes the call agree with the message and tells the model what changed. It only does this when the
rules understand every word of the message, because in "I make 8,000 a month and work in Brickell"
the model knows better than they do. When Alex comments on a new filter without searching, the
answer is refused, or the filter would be forgotten. The trace shows both cases as `filters`.

**Actions with consequences belong to people.** An agent can prepare a visit, but only the customer
sends the form, where the contact details are typed and never pass through a model.

**Every message leaves a trace** with the route and its reason, the models called, the tokens of
each layer, the tools, the handoffs, including the refused ones, and what the guardrails corrected.
The dashboard and `main.py --trace` show it. It keeps no text of the conversation.

**The quality is measured by outcome.** `app/evals` plays conversations and checks the state they
leave: the filters, the listing, the draft of the visit. The wording is free. When a model asks for
a minute, the evaluation waits, and when the rules answer in its place, the conversation fails. Run
it before changing a model or an instruction.

## Models

`llm/chain.py` joins the configured providers into a single model. When one refuses or takes too
long, the next one receives the same request in the same turn, and `llm/health.py` remembers who
has to rest and for how long:

| Failure | Rest |
|---|---|
| Limit per minute | what the provider asks, or one minute |
| Daily quota | what Groq asks, since it gives requests back along the day. For the others, until the reset: midnight in California for Google, midnight UTC for OpenRouter and Cloudflare |
| Refused key, or a model that was retired | one day, visible in the dashboard |
| No answer | 30 seconds |

Two settings follow from the small quotas. The providers' libraries do not retry on their own,
because each retry spends one more request. And the models reason as little as they allow, because
reasoning counts in the limit of tokens and could leave no room for the answer.

When nobody can answer, `app/offline` takes over with the same state, tools and handoffs. It reads
filters, dates and questions with rules and says what it did not understand. The interface marks
those answers.

## What was left out, and when to reconsider

- **A supervisor or a manager agent.** Reviewing each answer with a second model doubles the
  requests, and the reviewer may be wrong in the same way as the writer. What was worth reviewing
  can be checked by code. It makes sense again with a paid model and a kind of error that code
  cannot see, and the evals are the place to find out.
- **Several models in parallel, choosing the best answer.** It multiplies the use of the quota, and
  similarity between answers says little about whether a visit has the right date. The chain uses
  the same providers one after the other.
- **A vector database.** Listings are structured data: filters are exact, explainable and free.
  Embeddings would help with wishes such as "cozy" or "good for working from home", over the
  descriptions, once there are enough of them.
- **The checkpointer of LangGraph.** Nothing pauses in the middle of a message, so the state that
  matters is the one between messages, and the application already saves it.

## Changing things

- **A provider:** a branch in `llm/providers.py` and its place in `DEFAULT_CHAIN`. The tests in
  `tests/llm/test_chain.py` then send a whole conversation turn through its real client to a local
  server, which is how a wrong capability or a wrong parameter shows up without a key.
- **A tool:** a function with a clear name and description in the module of the agent. If the rules
  need it too, the logic goes in `app/tools`. A tool that saves something does it through the state.
- **An agent:** its name in `state.py`, its instructions, its section in `context.py`, a module that
  calls `make_agent`, an answer by rules in `app/offline` and at least one scenario in `app/evals`.
  Consider first whether a tool of an existing agent is enough: each agent adds handoffs, and
  handoffs cost calls.

## Known limits

- The rules read English and the vocabulary of rentals. What they do not recognize goes to the
  model, or gets an honest "I did not understand" when there is none.
- The limits per client, the locks and the rests of the models live in memory, for one process.
- Nothing tells the listing office about a visit yet.
