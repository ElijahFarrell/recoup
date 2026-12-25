# Recoup

An agent that gets your money back, and keeps at it for weeks.

**[Open the app](https://recoup-virid.vercel.app)** · [How it works](#architecture) · [Why it's built that way](docs/decisions.md)

![Recoup's landing page](docs/images/landing.png)

You say what went wrong: a dentist charged you twice, a forgotten subscription renewed, a refund never came. Recoup works out what kind of problem it is, writes to the company, waits for your OK, sends it, and follows up until there's an answer. Nothing goes out before you approve it, unless you give a case full access.

![A drafted email waiting for approval, with the case's details next to it](docs/images/approval.png)

## Why it's interesting

A chat agent lives for one request. A case lives for weeks: approvals wait for days, companies answer whenever they like, and servers restart in between. Most of this repo is about making an agent survive that.

- **Kill a worker mid-run and the case carries on.** Workers lease a case, send heartbeats and carry a fencing token, so another one takes over from the last checkpoint and the old one can't write any more. [leases.py](src/recoup/leases.py)
- **A retry doesn't act twice.** Emails, timers and events are written under a key made from the tool call, so a replayed step finds its own earlier write. [outbox.py](src/recoup/outbox.py)
- **An approval can wait for days** and holds no process open. The paused run is a checkpoint and a row, and whichever worker is free resumes it. [approvals.py](src/recoup/approvals.py)
- **Permission is checked where the action happens.** The agent can't talk its way past your approval: `send_email` looks for it in the database. An eval caught a run where the pause alone wasn't enough. [D44](docs/decisions.md)
- **Memory has a source.** What you typed is saved. What the agent read in an email waits for your yes. Facts go stale, and old ones are checked with you before they're used. [memory.py](src/recoup/memory.py)
- **The event log is the UI.** Every screen streams it, and reconnecting picks up from the last event. [events.py](src/recoup/events.py)
- **Graded on 67 simulated cases** with the real model, a simulated mailbox and a clock that skips weeks ahead. [evals/](evals/README.md)

![What Recoup remembers, where each fact came from, and when it was confirmed](docs/images/memory.png)

Built on [Deep Agents](https://github.com/langchain-ai/deepagents) and LangGraph, with FastAPI, Postgres and Next.js. It started as a way to learn how persistent agents work, and [docs/milestones.md](docs/milestones.md) has the failing tests it grew from. Signing in to the app is by invitation for now, but it runs on your own machine with one model key.

## Architecture

```
  web (Next.js) ─┐                       ┌──────────── workers (any number) ─────────────┐
  CLI (Typer) ───┼─► API (FastAPI) ─────►│ claim a case (lease + fencing token)          │
  inbound email ─┘    │  append to inbox  │ run its inputs one at a time:                 │
        ▲             │                   │   Deep Agent, thread_id = case_id             │
        │ SSE         │                   │   checkpoint every step                       │
        │ (Last-      ▼                   │ fire due timers → inbox                       │
        │  Event-ID)  ┌──────────────────────────────────────────────────────────────────┐
        └─────────────┤ SQLite / Postgres: cases · case_inbox · event_log · timers ·      │
                      │ approvals · outbox   +   LangGraph checkpoints                    │
                      └──────────────────────────────────────────────────────────────────┘
                                           │ outbox relay (the only code that sends)
                                           ▼
                                    EmailConnector (your Gmail, or a fake)
```

- **Everything goes through the inbox.** A web message, a CLI approval, an inbound email or a timer firing all become an inbox row for their case. Workers process each case's inputs in order, and one worker at a time per case.
- **Nothing waits in memory.** Between runs a case is just rows. A run that parks on an approval is a checkpoint plus an `approvals` row; it might be resumed days later by a different worker.
- **The agent never sends anything itself.** `send_email` only queues an outbox row, keyed by the tool call id, after you approve (or straight away, on a case you gave full access). The relay sends it.
- **It remembers you, not just the case.** Lasting facts (your insurer, an account number) are shared by all your cases. The agent saves only what you wrote yourself; anything it read elsewhere needs your yes, and old facts are checked with you before they go in an email.
- **The event log is the product's spine.** Every interface streams it over SSE, using `seq` as the event id, and it's the case's audit trail.

[docs/architecture.html](docs/architecture.html) has the full sketch, including what happens when a worker crashes (download it and open it in a browser). [docs/decisions.md](docs/decisions.md) has the reasons.

## Run it yourself

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), and Node for the web app. Without the optional keys, sending is fake and there is no login, so it's safe to play with.

```bash
uv sync
cp .env.example .env        # add AI_GATEWAY_API_KEY (only the worker needs it)
uv run recoup init-db        # create the tables (Alembic)

# three terminals:
uv run recoup serve          # API on :8000
uv run recoup worker         # runs the agent, 4 cases at once; start more than one if you like
uv run recoup new "Acme Health double charge" --details "Billed twice for my 11/3 visit, \$340 each. EOB says I owe \$340 total."
```

Then:

```bash
uv run recoup cases                       # list cases
uv run recoup watch case_1a2b3c4d         # live event stream (Ctrl-C, re-run: it picks up where it left off)
uv run recoup approvals case_1a2b3c4d     # what's waiting on you
uv run recoup approve apr_9f8e7d6c        # or: recoup reject apr_… --message "softer tone"
uv run recoup say case_1a2b3c4d "they called me, said they'd fix it"
uv run recoup email case_1a2b3c4d "We've removed the duplicate charge."   # simulate a reply
```

Web UI (optional, in another terminal):

```bash
cd web && npm install && npm run dev     # http://localhost:3000
```

Open the same case in the browser and in `recoup watch` at once. Approve it from either.

## Tests

Everything runs offline. A scripted fake model stands in for Claude, so no API key is needed.

```bash
uv run pytest                 # everything, including the graduated milestones
uv run pytest -m milestone    # milestones still in progress (none right now)
```

## Build it yourself

[docs/milestones.md](docs/milestones.md) has the list. Each milestone started as a red test; M1–M10 are done:

1. lease expiry
2. heartbeats
3. fencing tokens
4. idempotent outbox
5. resume after crash
6. event dedupe
7. relay retries
8. approval races
9. replay-safe timers
10. poison inputs

After those come a `kill -9` chaos script, WorkOS, matching replies to cases and the LangSmith Deployment comparison.

## Deploying

It runs on Vercel: the web app and the API as two services, with Postgres on Neon and sign-in through WorkOS (D29 and later in [docs/decisions.md](docs/decisions.md)).

Pushing to `main` deploys it once CI passes. The build applies new migrations (D39).

```bash
npx vercel@latest logs --environment production --since 10m
```

## Layout

```
src/recoup/
  api.py            HTTP API + SSE stream
  cli.py            `recoup` command (server, worker, and a client for the API)
  worker.py         claim → run inputs → release; also fires timers and relays the outbox
  vercel_app.py     the API plus worker passes, for Vercel
  orchestrator.py   sorts new problems and spots charges in email
  sorting.py        gives a new case its type, and splits several problems into cases
  email_scan.py     the daily scan and its findings
  messages.py       what the user writes, and how it settles whatever was waiting
  files.py          attached images, PDFs and text files
  steps.py          things only the user can do
  connectors.py     connected accounts, through Composio
  browser.py        the agent's web browser, through Kernel
  runner.py         one input → one agent run → events / approvals
  agent/            the Deep Agent: prompt, tools, bill-auditor subagent, playbooks/
  leases.py         claims, heartbeats, fencing            ← milestones 1-3
  inbox.py          per-case input queue                   ← milestone 10
  outbox.py         queue + relay for emails               ← milestones 4, 7
  approvals.py      parked runs waiting on a human         ← milestone 8
  memory.py         what it remembers about you, and the rules for it
  playbooks.py      how each kind of case is handled, and your own versions
  timers.py         durable follow-ups                     ← milestone 9
  events.py         append-only event log                  ← milestone 6
  live_reply.py     the reply being written right now, for streaming
  email/            sending (EmailConnector interface + fake) and reading Gmail (mailbox.py)
  checkpointing.py  SQLite / Postgres checkpointer
  models.py, db.py  SQLAlchemy tables and sessions
  testing.py        scripted fake model + helpers
alembic/            migrations
web/                Next.js UI, built from shadcn/ui components
tests/              offline tests; tests/milestones/ is yours
evals/              67 simulated cases graded with the real model (see evals/README.md)
langgraph.json      for the LangSmith Deployment milestone
```

## Configuration

`.env` (see `.env.example`):
- `MODEL`: `<provider>:<model>`, defaulting to `gateway:anthropic/claude-haiku-5.5` (Vercel AI Gateway). `anthropic:…` or `openai:…` call that provider directly.
- `AI_GATEWAY_API_KEY`, or the direct provider's key (`ANTHROPIC_API_KEY`, …).
- `DATABASE_URL` and `CHECKPOINT_URL`: SQLite under `data/` by default. Postgres works too. On Vercel, `DATABASE_URL_UNPOOLED` from Neon wins over both.
- `KERNEL_API_KEY` (optional): gives the agent a web browser. Without it, the agent gives you steps to do on websites instead. The free tier is enough.
- `COMPOSIO_API_KEY` (optional): turns on the Connectors page. With Gmail connected, approved emails are **really sent**. Without the key, sending is fake. The free tier is enough.
- `WEB_URL`: where you open Recoup.
- `WORKOS_API_KEY`, `WORKOS_CLIENT_ID`, `SESSION_COOKIE_KEY` and `INVITED_EMAILS` (optional locally, required on Vercel): signing in. Without them there is no login and everything belongs to one local user.
- `EVENT_POLL_SECONDS`: how often a live stream checks for new events.
- `RECOUP_API_URL`: where the CLI finds the API.
- Optional LangSmith tracing variables.

## License

[MIT](LICENSE)
