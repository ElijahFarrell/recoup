# Recoup

An agent that gets your money back, and keeps at it for weeks.

**[Open the app](https://recoup-virid.vercel.app)** · [How it works](#architecture)

![Recoup's landing page](docs/images/landing.png)

You say what went wrong: a dentist charged you twice, a forgotten subscription renewed, a refund never came. Recoup works out what kind of problem it is, writes to the company, waits for your OK, sends it, and follows up until there's an answer. Nothing goes out before you approve it, unless you give a case full access.

![A drafted email waiting for approval, with the case's details next to it](docs/images/approval.png)

## Why it's interesting

A chat agent lives for one request. A case lives for weeks: approvals wait for days, companies answer whenever they like, and servers restart in between. Most of this repo is about making an agent survive that.

- **Kill a worker mid-run and the case carries on.** Workers lease a case, send heartbeats and carry a fencing token, so another one takes over from the last checkpoint and the old one can't write any more. [leases.py](src/recoup/leases.py)
- **A retry doesn't act twice.** Emails, timers and events are written under a key made from the tool call, so a replayed step finds its own earlier write. [outbox.py](src/recoup/outbox.py)
- **An approval can wait for days** and holds no process open. The paused run is a checkpoint and a row, and whichever worker is free resumes it. [approvals.py](src/recoup/approvals.py)
- **Answers find their case.** Recoup checks the conversations it started, while you have the app open and once a day. Each answer goes into its case's inbox once, however many tabs are looking. [email_replies.py](src/recoup/email_replies.py)
- **Permission is checked where the action happens.** The agent can't talk its way past your approval: `send_email` looks for it in the database. An eval caught a run where the pause alone wasn't enough. [tools.py](src/recoup/agent/tools.py)
- **Reading the web is kept apart from your case.** Web pages can carry planted instructions, so a separate model call reads them. It sees the question and the pages, never the case, and has no tools. Code refuses a search with your details in it, and a draft says when its address came from the web. [web_safety.py](src/recoup/web_safety.py)
- **Memory has a source.** What you typed is saved. What the agent read in an email waits for your yes. Facts go stale, and old ones are checked with you before they're used. [memory.py](src/recoup/memory.py)
- **The agent never has your password.** You type it on a card, and Recoup types it into the website once, only if the browser's address is still the site the card named. It's in one request and never in the database, the event log or the conversation. [sign_in.py](src/recoup/sign_in.py), [login_form.py](src/recoup/login_form.py)
- **Delete means everywhere.** Deleting a case or an account removes every row in one transaction, then the agent's checkpoints, connected accounts, saved browser sign-ins and the login, retried until each is gone. What stays is a record of what was deleted and when, and what it cost to run, with nothing that was in it. [deletion.py](src/recoup/deletion.py)
- **Nobody can run up the bill.** Every model call is priced and checked against the person's monthly allowance before it's made, subagents included. At the limit a case pauses at its last checkpoint and later continues from there. [spending.py](src/recoup/spending.py)
- **Feedback without reading people's cases.** A thumbs down reaches whoever runs Recoup with the note and the names of the tools used. The case comes along only if its owner shares a copy, which stops at that message and leaves out files. [feedback.py](src/recoup/feedback.py)
- **The event log is the UI.** Every screen streams it, and reconnecting picks up from the last event. [events.py](src/recoup/events.py)
- **Graded on 70 simulated cases** with the real model, a simulated mailbox and a clock that skips weeks ahead. [evals/](evals/README.md)

![What Recoup remembers, where each fact came from, and when it was confirmed](docs/images/memory.png)

Built on [Deep Agents](https://github.com/langchain-ai/deepagents) and LangGraph, with FastAPI, Postgres and Next.js. The crash, retry and race cases each have a test in [tests/durability/](tests/durability). Anyone can sign up for [the app](https://recoup-virid.vercel.app) and gets a small free allowance each month. It also runs on your own machine with one model key.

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
uv run pytest
```

## Deploying

It runs on Vercel: the web app and the API as two services, with Postgres on Neon and sign-in through WorkOS.

Pushing to `main` deploys it once CI passes. The build applies new migrations.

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
  sign_in.py        the sign-in card: a password goes to the website, not to the agent
  login_form.py     finds and fills in a website's login form
  web_search.py     web searches, read by a model that never sees the case
  web_safety.py     what may go out to the web, and which addresses came from it
  features.py       feature flags, in WorkOS
  runner.py         one input → one agent run → events / approvals
  agent/            the Deep Agent: prompt, tools, bill-auditor subagent, playbooks/
  leases.py         claims, heartbeats, fencing
  inbox.py          per-case input queue
  slack/            cases in Slack: messages in, questions and results out
  outbox.py         queue + relay for emails
  approvals.py      parked runs waiting on a human
  spending.py       what every model call costs, and the limits
  memory.py         what it remembers about you, and the rules for it
  deletion.py       deleting a case or an account, everywhere
  playbooks.py      how each kind of case is handled, and your own versions
  timers.py         durable follow-ups
  events.py         append-only event log
  live_reply.py     the reply being written right now, for streaming
  email/            sending (EmailConnector interface + fake) and reading Gmail (mailbox.py)
  email_accounts.py  the mailboxes someone connected, by address
  checkpointing.py  SQLite / Postgres checkpointer
  models.py, db.py  SQLAlchemy tables and sessions
  testing.py        scripted fake model + helpers
alembic/            migrations
web/                Next.js UI, built from shadcn/ui components
tests/              offline tests; durability/ has the crashes, retries and races
evals/              71 simulated cases graded with the real model (see evals/README.md)
langgraph.json      for running the agent on LangSmith Deployment
```

## Configuration

`.env` (see `.env.example`):
- `MODEL`: `<provider>:<model>`, defaulting to `gateway:anthropic/claude-haiku-5.5` (Vercel AI Gateway). `anthropic:…` or `openai:…` call that provider directly.
- `AI_GATEWAY_API_KEY`, or the direct provider's key (`ANTHROPIC_API_KEY`, …). Web search needs the gateway key.
- `DATABASE_URL` and `CHECKPOINT_URL`: SQLite under `data/` by default. Postgres works too. On Vercel, `DATABASE_URL_UNPOOLED` from Neon wins over both.
- `KERNEL_API_KEY` (optional): gives the agent a web browser. Without it, the agent gives you steps to do on websites instead. The free tier is enough.
- `COMPOSIO_API_KEY` (optional): turns on the Connectors page. With Gmail connected, approved emails are **really sent**, from the mailbox shown on the draft. People can connect several. Without the key, sending is fake. The free tier is enough.
- `WEB_URL`: where you open Recoup.
- `WORKOS_API_KEY`, `WORKOS_CLIENT_ID` and `SESSION_COOKIE_KEY` (optional locally, required on Vercel): signing in. Without them there is no login and everything belongs to one local user. Web search can be switched off for some or all people with a `web-search` feature flag in WorkOS.
- `PERSON_MONTHLY_DOLLARS`, `APP_DAILY_DOLLARS` and `UNLIMITED_EMAILS`: what each person may spend on models and browsers in a month (default $0.50), the whole app in a day ($1), and who has no limit. They only apply where people sign in.
- `SLACK_CLIENT_ID`, `SLACK_CLIENT_SECRET`, `SLACK_SIGNING_SECRET` and `ENCRYPTION_KEY` (optional): lets people open cases and approve emails from their direct messages in Slack. Make the app from [slack-app.json](slack-app.json), with your own address in its three URLs.
- `EVENT_POLL_SECONDS`: how often a live stream checks for new events.
- `RECOUP_API_URL`: where the CLI finds the API.
- Optional LangSmith tracing variables.

## License

[MIT](LICENSE)
