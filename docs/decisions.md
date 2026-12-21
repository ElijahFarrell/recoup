# Chase — decision log

Short records of the choices behind Chase. Add a new entry when a decision changes rather than editing the old one, so the reasoning history stays intact. The architecture sketch is [architecture.html](architecture.html).

**Status key:** ✅ decided · 🕒 decided, built later · ❓ open

## Stack at a glance

| Piece | We use | When |
|---|---|---|
| Agent loop | Deep Agents (`deepagents`) on LangGraph; model from `MODEL` | now |
| Model access | Vercel AI Gateway (`gateway:anthropic/claude-haiku-5.5`); direct providers by config | now |
| API + streaming | FastAPI; SSE over the durable event log, resumable with `Last-Event-ID` | now |
| Workers | Python worker processes: claim a case, heartbeat the lease, fence every write | now |
| Database | SQLite locally → Postgres (Neon) in production | now → later |
| ORM + migrations | SQLAlchemy 2.0 + Alembic | now |
| Checkpoints | `langgraph-checkpoint-sqlite` → `langgraph-checkpoint-postgres` | now → later |
| CLI | Typer | now |
| Email | `EmailConnector` interface: `FakeEmailConnector` now → Composio Gmail | now → later |
| Agent tools | Composio toolkits, read-only for the agent | later |
| Web app | Next.js, deployed on Vercel | later |
| Auth | WorkOS AuthKit | later |
| Tracing | LangSmith | now (optional key) |
| Evals | Deterministic checks in pytest + LangSmith datasets/experiments | later (M18) |
| Tests | pytest + a scripted fake chat model, offline | now |
| Sandbox | LangSmithSandbox or Vercel Sandbox | later |
| Backend hosting | ❓ open | later |

---

## D1 · Build Chase, a durable case manager for life admin ✅
*2026-12-17*

**Decision:** Chase opens a *case* ("get my $340 back"), drafts messages, tracks replies, schedules follow-ups and escalates, asking before anything goes out in the user's name. Medical-bill disputes are the example case type in fixtures and tests.

**Why:** the pain is real and measurable. KFF: 43% of US adults have received a medical bill they thought was wrong. Commonwealth Fund: 38% of people who disputed one got it reduced or removed, yet fewer than half dispute. Money is lost to follow-through, not to losing the dispute, and weeks of event-driven follow-through is exactly what persistent agents are for. It's also easy to dogfood.

**Alternatives:** Night Shift (background codebase maintainer: crowded market), Invoice Chaser (a narrower slice of Chase; possible vertical later), Incident Shepherd (crowded, hard to dogfood).

**Guardrail:** position Chase as an organized assistant the user approves, never as legal advice (see the FTC's 2025 order against DoNotPay).

## D2 · Python + Deep Agents backend, Next.js frontend ✅
*2026-12-17*

**Decision:** the backend is Python (`deepagents`, LangGraph, LangChain, FastAPI) plus worker processes, run locally to start. The frontend is Next.js, deployed to Vercel later.

**Why:** LangChain gives us integrations, MCP adapters and LangSmith out of the box, and the teaching repo already has working Deep Agents patterns. Next.js on Vercel is the easiest path for the UI.

## D3 · Build our own runtime first; compare with LangSmith Deployment later ✅
*2026-12-17*

**Decision:** we hand-build the persistent-agent runtime: inbox, leases, timers, approvals, outbox and event log. The agent stays a plain compiled graph exposed through `langgraph.json`, so a later milestone can deploy the same graph to LangSmith Deployment and compare.

**Why:** the learning (and the interview material) lives in exactly those pieces. LangSmith gives us threads, runs, crons, double-texting and resumable streams, but exactly-once sends, inbound email and a durable audit trail stay ours either way.

## D4 · Postgres in production, SQLite locally; not Convex ✅
*2026-12-17*

**Decision:** SQLite for local dev and tests, Postgres (Neon or similar) in production.

**Why:**
- There is an official LangGraph Postgres checkpointer. We found no Convex checkpointer.
- Convex server functions are TypeScript; its Python client only calls them.
- The queue relies on Postgres features (`SKIP LOCKED`, `ON CONFLICT`, fenced writes).
- Convex's "realtime for free" would hide the event log and SSE work that this project exists to teach.
- Hosted Postgres works from any backend host, so the Vercel integration isn't the deciding factor.

**Consequence:** SQLite has no `SKIP LOCKED`. The base claim is a compare-and-set `UPDATE … WHERE lease expired`, which works on both databases; `SKIP LOCKED` is a Postgres-only speed-up when many workers compete.

## D5 · SQLAlchemy 2.0 + Alembic ✅
*2026-12-17*

**Decision:** typed SQLAlchemy models for Chase's tables and Alembic for migrations. The claim, fencing and outbox statements are written explicitly, not left to the ORM session.

**Why:** the ORM handles CRUD, types, migrations and SQLite/Postgres portability. Leaving lease-critical writes to the session's implicit flushes would hide when a write actually happens.

**Consequence:** LangGraph owns the checkpoint tables. The ORM manages only `cases`, `case_inbox`, `event_log`, `timers`, `approvals` and `outbox`.

## D6 · Workers, leases and fencing ✅
*2026-12-17*

**Decision:**
- A case has an assigned **agent type** (playbook, prompt, tools), never an assigned worker. Any worker can run any case.
- A worker claims a case with a 30s lease, heartbeats every ~10s, and increments `lease_version` (the fencing token) on each claim.
- Every write includes `WHERE lease_version = :mine`, so a worker that lost its lease writes nothing.
- On takeover, if `get_state().next` is non-empty, resume with `invoke(None)`; otherwise start a run on the next inbox input.
- Inputs are marked done only when the run finishes. After N failed attempts an input goes to a dead-letter table.

**Why:** all of a case's state lives in Postgres, so a crash costs at most one replayed step. The checkpointer commits on its own connection, so nothing spans one transaction: every write must be idempotent or fenced.

## D7 · Side effects go through the outbox ✅
*2026-12-17*

**Decision:**
- The agent's `send_email` tool only inserts an outbox row with `idempotency_key = hash(case_id, tool_call_id)` (`ON CONFLICT DO NOTHING`).
- The outbox relay is the only code that sends, and it passes the same key to the provider where supported.
- Events are deduplicated on `(run_id, step, kind)`.

**Why:** LangGraph resumes at the step level, so a tool can run twice after a crash. We call this "effectively once", not true exactly-once.

## D8 · WorkOS AuthKit for user auth 🕒
*2026-12-17*

**Decision:** WorkOS AuthKit handles Chase login and sessions. Its user id is the `user_id` we pass to Composio.

**Built:** later, as a milestone. The scaffold uses a single dev user.

## D9 · Composio for agent tools; fake email connector for now 🕒
*2026-12-17*

**Decision:**
- Agent tools come from Composio (`composio-langchain`). The agent gets **read-only** tools only, such as searching the inbox or reading a thread.
- Anything that acts on the user's behalf is never an agent tool. It goes through approval → outbox → relay.
- Email sits behind an `EmailConnector` interface: `FakeEmailConnector` now, `ComposioEmailConnector` later. Later, the `GMAIL_NEW_GMAIL_MESSAGE` trigger posts to `/webhooks/email`, and the relay sends through Composio.

**Webhook rules:** verify the signature, dedupe on the Gmail message id (deliveries can repeat), and map email to case via the Gmail thread id, with a per-case reply-to address as fallback.

**Tradeoffs we accept:** a third party holds users' tokens (revisit before handling real medical data). For production, we probably want our own Google OAuth app, which brings Google's verification requirements back.

**Rejected for this role:** WorkOS Pipes. It also manages OAuth tokens, but Composio adds ready-made toolkits and triggers.

## D10 · Model and keys ✅
*2026-12-17*

**Decision:** the model is read from `MODEL` (default `anthropic:claude-opus-5-5`). `ANTHROPIC_API_KEY` lives in `.env`, which is never committed. Tests run offline with a scripted fake chat model and need no key.

---

## D11 · Case notes live in agent state, checkpointed per case ✅
*2026-12-17*

**Decision:** the agent's `/case/*.md` notes use Deep Agents' default `StateBackend`, so they're stored in the checkpoint of the case's own thread. Skills are read from disk through a `CompositeBackend` route at `/skills/`, and writes there are denied.

**Why:** a case is one thread, so per-thread state is exactly per-case storage, with no extra namespace plumbing. Switch to `StoreBackend` if notes ever need to be shared across cases or read outside a run.

## D12 · Evals in two layers 🕒
*2026-12-17*

**Decision (direction, built in M18):**
1. Deterministic properties checked in pytest on every commit:
   - nothing is sent without approval;
   - every send is followed by a scheduled follow-up;
   - no invented numbers: every amount and date in a draft appears in the case inputs.
2. Model-quality evals in LangSmith, run on demand:
   - scenario datasets (bill + EOB + replies over time);
   - trajectory checks;
   - an LLM judge for email quality;
   - multi-turn simulations that advance time.

**Why:** the costliest failures (unapproved sends, hallucinated amounts) can be checked cheaply and deterministically. Judgment calls need real-model experiments.

## D13 · Heartbeat on a thread; fence by touching the case row ✅
*2026-12-17*

**Decision:**
- **Heartbeat:** `LeaseKeeper` renews the lease every 10s on a background thread with its own DB session. If a renewal finds the lease gone, it sets a flag, and the runner checks that flag between graph steps and stops with `LeaseLost`. After a full lease period with no successful renewal (the DB is unreachable), the keeper assumes the lease is lost.
- **Fence:** `assert_lease_held` is the first statement of every worker write transaction: `UPDATE cases SET lease_version = lease_version WHERE id = ? AND lease_owner = me AND lease_version = N`. Zero rows raises `LeaseLost`.
- **Losing a lease isn't a failure:** the worker stops without counting an attempt or emitting `run.failed`, and the new owner retries the input.

**Why:**
- One Opus call or one bill-auditor subagent run can outlast a 30s lease, so renewing only between steps would force a long lease and slow failover.
- An UPDATE (not a SELECT) holds the case row's write lock until commit, so on Postgres a takeover can't land between the check and the write. On SQLite it takes the database write lock. The thread's flag is about stopping promptly; the fence is what guarantees safety.

**Alternatives:** heartbeat between steps only; SELECT-then-write (racy under READ COMMITTED without `FOR UPDATE`); a fence in each write's WHERE clause (precise, but every write site must remember it).

**Accepted limitation:** lease times come from worker clocks, which assumes clock skew stays far below 30s. Switching to database time (`now()`) is the fix if that ever matters.

## D14 · Replays, races and failures (M4–M10) ✅
*2026-12-17*

**Decision:**
- **One idempotency helper:** `db.insert_once` gives every write that a replay can repeat (outbox, timers, deduped events) the same shape: look up by key, otherwise insert inside a SAVEPOINT, and on a unique violation return the row that won. A named unique constraint backs each key:
  - `uq_outbox_idempotency_key`
  - `uq_timers_idempotency_key`
  - `uq_event_log_case_dedupe_key`
- **Crashed runs:** a run that died mid-way (steps left in `state.next`, no interrupts) belongs to the input that's still pending, so the runner resumes it with `stream(None)` rather than re-sending the input. A parked run is told apart by its interrupts.
- **Approvals:** the decision is a compare-and-set (`UPDATE … WHERE status = 'pending'`). The resume is queued in the same transaction, so only the winner queues one, and the loser gets a 409 that says who won.
- **Failed inputs** back off for 30s, then 60s, and go dead after 3 attempts. A case with an input in backoff isn't claimable, so its inputs still run in order.
- **Failed sends** are retried per row, so one bad email blocks nothing. After 5 attempts the row is marked `failed`.
- **Giving up is visible:** a dead input or a failed email sets the case to `needs_attention`, via one helper (`cases.set_case_status`), and logs an event.

**Why:**
- Lookup-first alone races under concurrency; constraint-only adds a failed INSERT to every replay. Combining them is cheap and correct on SQLite and Postgres.
- The savepoint is needed because on Postgres a failed INSERT would otherwise abort the caller's whole transaction.

**Known gaps:**
- The relay retries on every worker pass with no backoff, so 5 attempts happen within seconds.
- Two relays could pick the same row. The provider idempotency key prevents a double send, but it's still a wasted call.
- On SQLite, a lost insert race surfaces as a busy/locked error and a retry rather than as an IntegrityError. Postgres takes the IntegrityError path (M11).
- Dead inputs are a status, not a separate dead-letter table.

## D15 · Models through Vercel AI Gateway, provider-neutral by config ✅
*2026-12-17*

**Decision:** the default `MODEL` is `gateway:anthropic/claude-opus-5.5`. It goes through Vercel AI Gateway's OpenAI-compatible endpoint (LangChain `ChatOpenAI`, base URL `https://ai-gateway.vercel.sh/v1`, `AI_GATEWAY_API_KEY`). Any other `provider:model` goes straight to that provider through `init_chat_model`. All of this lives in `agent/model.py`. This supersedes the model part of D10.

**Why:** usage is paid from existing Vercel credits, and one key reaches every provider, so we aren't locked into one model vendor. Leaving the gateway is a one-line config change.

**Tradeoff:** Claude-specific features (extended thinking, prompt caching) may not all pass through the OpenAI-compatible API. If they matter, the gateway's Anthropic-compatible endpoint with `ChatAnthropic` is the alternative.

## D16 · Haiku 5.5 is the default model, to keep costs down ✅
*2026-12-17*

**Decision:** the default `MODEL` is `gateway:anthropic/claude-haiku-5.5`. This supersedes the model named in D15; the gateway setup is unchanged.

**Why:** cost while building and testing. For a stronger model, set `MODEL=gateway:anthropic/claude-opus-5.5` in `.env`. The M18 evals are the place to measure how much quality Haiku gives up on drafts and bill audits.

## D17 · Speed: fewer model calls, no waiting between steps ✅
*2026-12-21*

**Decision:**
- **The playbook is in the system prompt**, not a Deep Agents skill. As a skill, each new case spent a model call reading it. With several playbooks, pick one by the case's `agent_type`.
- **Less output.** The agent no longer keeps `timeline.md` (the event log already does), writes `facts.md` only when it learns something, and keeps replies to two or three sentences. This narrows the notes in D11 to facts.
- **Polling is every 0.1s** in the worker and the SSE endpoint (was 1s and 0.5s).
- **One worker process runs 4 cases at once** (`chase worker --concurrency N`), one thread each, plus a scheduler thread so a long run never delays an approved email. Leases work per thread exactly as they do per process.
- **Prompt caching** through the gateway (`caching: auto`). It didn't change latency measurably; it makes the repeated input cheaper.

**Measured** (Haiku 5.5, medians or single walkthroughs, so treat them as rough):

| | Before | After |
|---|---|---|
| Agent picks up a new input | 0.4–0.9s | about 0.15s |
| First draft ready | about 8s | 7–8s (no real change) |
| Reply after an approval | 2.5s | 1.0–1.6s |
| 4 cases opened at once | one after another | all drafted in 7.8s |

**What's left:** the first draft is one model call that writes 1,000–2,000 tokens, about half of them thinking. Lower reasoning effort cut thinking by roughly 40% and time by about 13% in a small sample. It waits for the M18 evals, because it may cost quality. Token streaming (M14) is what would make the wait feel short.

**Tradeoff:** 0.1s polling is cheap on SQLite. On Postgres (M11), replace it with `LISTEN/NOTIFY` rather than having every worker poll ten times a second.

## D18 · The web app is built from shadcn/ui components ✅
*2026-12-21*

**Decision:** Tailwind CSS v4 plus the official shadcn/ui (Base UI, the default "nova" style), including its chat pieces: `Message`, `Bubble`, `MessageScroller`, `Trace` and `InputGroup`. The component source is copied into `web/components/ui/`. Case agents are listed in a sidebar, and a case reads as a conversation with the approval card at the end. Hooks and `lib/` are unchanged in role: the UI still renders our own event log.

**Why:** the owner didn't like the hand-made look and wanted prebuilt components for free.

**Alternatives:** shadcn.io, an independent site with a similar catalog. Its install commands need an account token, and its blocks are paid. The AI SDK's `useChat` hook doesn't fit, because it assumes one request streams one reply, while our runs outlive any request.

## Open questions ❓

- **Backend hosting:** a container host (Fly, Railway) suits long-lived workers. Vercel functions would turn each job into one function call. LangSmith Deployment is the comparison milestone.
- **Postgres provider:** Neon is the default assumption; Supabase is also an option.
- **Scheduler in production:** a tick loop inside a worker, or an external cron calling `/internal/tick`.
