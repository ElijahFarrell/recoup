# Chase

A durable case manager that chases refunds, billing errors and disputes for weeks, and asks before it speaks for you.

You open a case ("Acme Health billed me twice for my 11/3 visit"). Chase reads the bill, drafts the dispute, waits for your approval, sends it, schedules a follow-up in 10 days, notices when the reply arrives, and keeps going until the money's back. A case can stay open for weeks without any process waiting on it.

Built on [Deep Agents](https://github.com/langchain-ai/deepagents) and LangGraph. It's a learning project for persistent agents, with these goals:
- runs that survive crashes;
- an event log you can stream and reconnect to;
- several interfaces on one case;
- approvals that stay pending for days;
- timers;
- exactly-once side effects.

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
                                    EmailConnector (fake now, Composio later)
```

- **Everything goes through the inbox.** A web message, a CLI approval, an inbound email or a timer firing all become an inbox row for their case. Workers process each case's inputs in order, and one worker at a time per case.
- **Nothing waits in memory.** Between runs a case is just rows. A run that parks on an approval is a checkpoint plus an `approvals` row; it might be resumed days later by a different worker.
- **The agent never sends anything itself.** `send_email` only queues an outbox row, keyed by the tool call id, after you approve. The relay sends it.
- **The event log is the product's spine.** Every interface streams it over SSE, using `seq` as the event id, and it's the case's audit trail.

See [docs/architecture.html](docs/architecture.html) for the full sketch, including what happens when a worker crashes. See [docs/decisions.md](docs/decisions.md) for why each piece is what it is.

## Quick start

```bash
uv sync
cp .env.example .env        # add AI_GATEWAY_API_KEY (only the worker needs it)
uv run chase init-db        # create the tables (Alembic)

# three terminals:
uv run chase serve          # API on :8000
uv run chase worker         # runs the agent, 4 cases at once; start more than one if you like
uv run chase new "Acme Health double charge" --details "Billed twice for my 11/3 visit, \$340 each. EOB says I owe \$340 total."
```

Then:

```bash
uv run chase cases                       # list cases
uv run chase watch case_1a2b3c4d         # live event stream (Ctrl-C, re-run: it picks up where it left off)
uv run chase approvals case_1a2b3c4d     # what's waiting on you
uv run chase approve apr_9f8e7d6c        # or: chase reject apr_… --message "softer tone"
uv run chase say case_1a2b3c4d "they called me, said they'd fix it"
uv run chase email case_1a2b3c4d "We've removed the duplicate charge."   # simulate a reply
```

Web UI (optional, in another terminal):

```bash
cd web && npm install && npm run dev     # http://localhost:3000
```

Open the same case in the browser and in `chase watch` at once. Approve it from either.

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

After those come Postgres, a `kill -9` chaos script, WorkOS, Composio, evals and the LangSmith Deployment comparison.

## Layout

```
src/chase/
  api.py            HTTP API + SSE stream
  cli.py            `chase` command (server, worker, and a client for the API)
  worker.py         claim → run inputs → release; also fires timers and relays the outbox
  runner.py         one input → one agent run → events / approvals
  agent/            the Deep Agent: prompt, tools, bill-auditor subagent, playbooks/
  leases.py         claims, heartbeats, fencing            ← milestones 1-3
  inbox.py          per-case input queue                   ← milestone 10
  outbox.py         queue + relay for emails               ← milestones 4, 7
  approvals.py      parked runs waiting on a human         ← milestone 8
  timers.py         durable follow-ups                     ← milestone 9
  events.py         append-only event log                  ← milestone 6
  email/            EmailConnector interface + fake
  checkpointing.py  SQLite / Postgres checkpointer
  models.py, db.py  SQLAlchemy tables and sessions
  testing.py        scripted fake model + helpers
alembic/            migrations
web/                Next.js UI, built from shadcn/ui components
tests/              offline tests; tests/milestones/ is yours
langgraph.json      for the LangSmith Deployment milestone
```

## Configuration

`.env` (see `.env.example`):
- `MODEL`: `<provider>:<model>`, defaulting to `gateway:anthropic/claude-haiku-5.5` (Vercel AI Gateway). `anthropic:…` or `openai:…` call that provider directly.
- `AI_GATEWAY_API_KEY`, or the direct provider's key (`ANTHROPIC_API_KEY`, …).
- `DATABASE_URL` and `CHECKPOINT_URL`: SQLite under `data/` by default. Postgres needs `uv sync --extra postgres`.
- `CHASE_API_URL` and `CORS_ORIGINS`
- Optional LangSmith tracing variables.
