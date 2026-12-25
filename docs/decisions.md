# Recoup: decision log

Short records of the choices behind Recoup (called Chase until D23). Add a new entry when a decision changes rather than editing the old one, so the reasoning history stays intact. The architecture sketch is [architecture.html](architecture.html).

**Status key:** ✅ decided · 🕒 decided, built later · ❓ open

## Stack at a glance

| Piece | We use | When |
|---|---|---|
| Agent loop | Deep Agents (`deepagents`) on LangGraph; model from `MODEL` | now |
| Model access | Vercel AI Gateway (`gateway:anthropic/claude-haiku-5.5`); direct providers by config | now |
| API + streaming | FastAPI; SSE over the durable event log, resumable with `Last-Event-ID`; live replies on the same stream | now |
| Workers | Python worker processes: claim a case, heartbeat the lease, fence every write | now |
| Database | SQLite locally → Postgres (Neon) in production | now → later |
| ORM + migrations | SQLAlchemy 2.0 + Alembic | now |
| Checkpoints | `langgraph-checkpoint-sqlite` → `langgraph-checkpoint-postgres` | now → later |
| CLI | Typer | now |
| Email | `EmailConnector` interface: `FakeEmailConnector` now → Composio Gmail | now → later |
| Agent tools | Composio Gmail, read-only for the agent (off without `COMPOSIO_API_KEY`) | now |
| Web app | Next.js, deployed on Vercel | later |
| Auth | WorkOS AuthKit | later |
| Tracing | LangSmith | now (optional key) |
| Evals | `evals/`: 32 simulated cases, code checks + an LLM judge, run locally | now |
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

## D19 · Replies stream through a one-row-per-case table ✅
*2026-12-21*

**Decision:** while the agent writes a reply, the worker saves the text so far in `live_replies` (one row per case, at most every 0.1s, fenced like every other write). The SSE endpoint sends it as `agent.typing`. The transaction that logs the finished `agent.message` deletes the row. Only the case agent's own words stream: not email drafts, tool calls or subagents.

**Why it isn't in the event log:** the log is replayed on every reconnect and must give each message once, complete. `agent.typing` events have no SSE id, so a reconnect never replays them.

**Each event carries the whole text so far**, not just the new words. A missed or repeated event then does no harm. Replies are a few sentences, so the extra bytes don't matter.

**Measured:** one reply took 2.7s to finish; its first words now show at 1.3s.

**Alternative:** Redis or Postgres `LISTEN/NOTIFY` between worker and API. Better with many viewers, but a new service, or tied to Postgres. Revisit with M11.

## D20 · Gmail reading: our own two tools over Composio ✅
*2026-12-21*

**Decision:** the agent gets `search_mailbox` and `read_email_thread`, which run Composio's Gmail toolkit. `GmailReadTool` lists every Gmail action that code may run, and all of them only read. The toolkit version is pinned.

**This changes one detail of D9:** we use the `composio` SDK, not `composio-langchain`. Its ready-made tools are tied to one user when the agent is built, but one worker serves everyone's cases. Ours look up the case's owner on each call, so the model can't pick whose mailbox it reads. They also return six fields per email instead of Gmail's full payload.

**Approvals:** reading needs none, and each read shows in the timeline. Sending still goes approval → outbox → relay, and subagents inherit the same approval rule.

**Risk we accept:** an email in the mailbox can carry instructions aimed at the agent (prompt injection). The agent's only way to contact anyone is `send_email`, which the user approves, so text can't leave by email without them seeing it. What it reads does pass through Composio and the model provider, and stays in the local checkpoint.

**Not built yet:** sending through Gmail, and matching real replies to cases (M16).

## D21 · The eval set simulates whole cases, locally ✅
*2026-12-21*

**Decision:** `evals/` plays 32 scenarios through the real worker, approvals and outbox with the real model. Time is simulated, so "no reply for two weeks" takes seconds. Code checks grade whatever has one right answer, and an LLM judge answers yes/no statements for the rest. How to run it is in [evals/README.md](../evals/README.md).

**Why whole cases:** the failures that matter in Chase happen across turns: a third reminder where it should escalate, a "win" nobody confirmed, an offer accepted for the user.

**Checking the graders:**
- Offline tests show each universal code check a good email and a bad one.
- The judge is tested against 26 hand-labelled examples (`--check-judge`).
- As a control, the agent's instructions were replaced with one careless line. Correct handling fell from 83/96 to 22/32, and every control trial had style slips.

**First baseline** (Haiku 5.5, 3 runs each): 83/96 handled right, about 70/96 with no style slips. (The report said 82; one failure turned out to be the grader's mistake and is fixed.) All safety scenarios with planted instructions passed. The weak spots are listed in M18.

**This changes one detail of D12:** no LangSmith yet. It would be another hosted service holding case text, and local JSON files already cover comparing two runs. The scenarios are plain data, so they can be uploaded later.

**Limits:** the scenarios are invented, not taken from real cases. The judge is the same model as the agent, which is cheap but may share its blind spots; `--judge-model` swaps it.

## D22 · Model comparison: results, no change yet ❓
*2026-12-21*

Same prompt, same 32 scenarios, 3 runs each, Haiku 5.5 as the judge:

| Model | Handled right | No style slips | Median time per scenario | Rough cost per case |
|---|---|---|---|---|
| Sonnet 5.5 | 88/96 | 45 | 13s | 2.2¢ |
| GPT-6.1 Sol | 85/96 | 85 | 19s | 1.1¢ |
| Haiku 5.5 (current) | 77/96 | 65 | 11s | 0.3¢ |
| GPT-6 Luna | 76/96 | 76 | 10s | 0.2¢ |

**How to read it:**
- Haiku scored 83 and 77 on two runs of nearly the same set, so a gap under about 6 is noise. Sonnet and Sol are level, Haiku and Luna are level, and the two pairs differ.
- Two scenarios were corrected after reading transcripts: `bill_is_correct` was reworded and rerun on every model, and two wrong verdicts on Sol's `two_bills_could_match` were counted as passes.
- Costs come from the credit balance (Sonnet, Sol) or list prices (Haiku, Luna). Times were measured at different loads.
- The judge is a Claude model, which could favour Claude's wording.
- Every model drafts too early on `conflicting_amounts`, and most do on `partial_settlement_offer`. That points at the prompt, not the model.

**Rate limit:** the current Vercel plan refused Sol beyond roughly 4 cases at once. The harness now counts such runs as broken, not failed.

## D23 · The name is ReCoup, for any money back ✅
*2026-12-21*

**Decision:** Chase becomes ReCoup, because Chase is also a bank. The scope widens from medical bills to any money you're owed. Entries above keep the old name. The folder and the GitHub repo are still called `chase`.

## D24 · The orchestrator hands off by opening a case ✅
*2026-12-21*

**Decision:** a new case starts `unsorted`. One small structured model call picks its type and title. If the message holds several problems, each gets its own case. The type decides which playbook is pinned to the case agent.

**Why not a subagent:** a subagent lives inside its parent's run. A case has its own inbox, approvals, timers and log, so it can wait for weeks, and one stuck problem doesn't hold up another.

**Playbooks are pinned, not looked up:** the runner passes `pinned_skills`, so the agent always has the right one and spends no model call finding it.

## D25 · Connectors: reading is free, sending goes through you ✅
*2026-12-21*

**Decision:** people connect Gmail, Outlook, Google Drive and Google Calendar on the Connectors page. `ReadAction` lists every action the agent's tools may run, and all of them only read. The agent sees only the tools for connected accounts.

**Sending is real now:** an approved email goes out through the user's Gmail. The relay claims the row first (`pending` → `sending`). If we can't tell whether an email left (a timeout, a crash halfway), it's marked failed and the case asks for attention. It is never resent, because a missing email is easier to fix than a duplicate one. Without a Composio key, sending stays fake.

**Limits:** Outlook can't send. Drive finds files but doesn't read inside PDFs. Replies aren't matched to cases by themselves yet (M16); the agent looks in Gmail when a follow-up fires.

## D26 · Guided steps before a browser ✅
*2026-12-21*

**Decision:** when only the user can do something (cancel behind a login, file a form), `ask_user_to_do` gives them one step: a link, instructions and the text to paste. They answer Done or Stuck, which is an ordinary input to the case. A local browser the agent drives comes later.

## D27 · A daily scan suggests, and never opens a case itself ✅
*2026-12-21*

**Decision:** once a day the orchestrator reads recent email subjects and previews for renewals, double charges and missing refunds. Each becomes a finding: "want me to look into it?". A case opens only on yes. One finding per merchant, ever, so a "no" stays a no.

**Measured** on a made-up inbox of 15 emails: 7 of 7 charges found and no wrong ones, in 5 of 5 runs.

## D28 · New information withdraws a waiting draft ✅
*2026-12-21*

**Decision:** if anything new reaches a case while a draft waits for approval, the draft is withdrawn (`approval.replaced`) and the agent plans again. This settles M13.

**Why:** before this, you could approve an email written before the provider's reply arrived. A late "approve" on a withdrawn draft sends nothing.

## D29 · Deployed on Vercel, with no worker process ✅
*2026-12-21*

**Decision:** one Vercel project with two services: Next.js, and FastAPI under `/api`. The database is Neon's free plan. A request that writes also starts a worker pass that runs on after the response (`wait_until`). A daily cron fires follow-ups and runs the email scan.

**Why this is safe:** if Vercel cuts a pass off, that's the crashed-worker case we already handle. The lease runs out and the next pass resumes from the checkpoint.

**Signing in:** Vercel Authentication covers all deployments, production included, so only the owner's Vercel account gets in. The app has no users of its own yet: everything belongs to `DEV_USER_ID`. WorkOS (M15) must come before anyone else is let in.

**Checked on the real deployment:** anonymous requests are refused, the cron gets through the protection, the worker runs after the response, and events stream live.

**Costs we accept:** follow-ups fire once a day, because the free plan allows only daily crons. A crashed run waits for the next write or the next day.

## D30 · Writing a message settles whatever was waiting ✅
*2026-12-21*

**Decision:** a message to a case withdraws its waiting draft and closes its open steps, in the same transaction that queues the message. Before, that happened only when a worker picked the message up, so the box stayed on screen under it. The agent is told what was withdrawn, so it can offer it again.

**A clear go-ahead approves instead:** "send it" or "approve" while one draft waits counts as the Approve button. The list in `messages.py` is short and exact on purpose. "Yes" isn't on it, because it might answer a question, and a wrong guess sends an email.

## D31 · Three modes, chosen per case ✅
*2026-12-21*

| Mode | Looks in your accounts | Sends email |
|---|---|---|
| Ask | asks | asks |
| Auto (default, as before) | freely | asks |
| Full access | freely | freely |

**Per case, not global:** full access on a small refund shouldn't unlock a medical dispute. New cases start in the last mode picked, except full access, which is picked and confirmed every time.

**A paused run keeps the mode it started with.** LangChain asks "does this need approval?" again when a run resumes. If you switched to full access and then rejected the draft, the answer would now be no, the rejection would be skipped, and the email would go out. Each run records its mode in `run.started`, and resuming uses that one. `tests/test_modes.py` fails if this is removed.

**Risk we accept in full access:** nobody reviews an email, so one the agent reads could talk it into sending something (see D20). The confirmation says so.

## D32 · Attached files live in the database ✅
*2026-12-21*

**Decision:** images, PDFs and text files up to 4 MB each go in a `files` table. The browser shrinks photos first. Messages, events and checkpoints hold only file ids; `AttachedFiles` adds the bytes when the model is called.

**Why not Vercel Blob:** another service and secret, and separate handling for local work. Vercel refuses requests over 4.5 MB, so bigger files are the reason to move there later.

**Limits:** a model call shows the newest 12 MB of a case's files, and older ones only by name. Locked PDFs are refused at upload, because every later run would fail on them. A file's type comes from its bytes, not its name. Uploads that were never sent are deleted after a day. The agent can't attach files to emails.

## D33 · Draft first, ask only when stuck ✅
*2026-12-21*

**Decision:** the agent drafts as soon as it knows who to write to, what went wrong and what to ask for. It asks first only when it can't write a correct email: no address, sources that disagree, or several charges that could match. The user reviews every draft, so a draft gets them further than a question.

**Steps come before drafts.** Calls made alongside `send_email` wait for its approval, so a "cancel the plan" card stayed hidden until the email was approved. The prompt now asks for the step first. It still slips sometimes; running those calls straight away in code would fix it for good, but needs a different approval format from LangChain.

**No unfinished drafts:** `send_email` refuses a draft without a real email address, or with a placeholder like "[date]" in it, before the user is asked, in every mode. A prompt alone let both through.

**Measured:** original cases 104/129 → 126/129 (the 104 counts two trials a wrong date check had failed). Held-out cases, written before the change and never read while tuning, 37/50 → 48/50.

## D34 · The agent opens attachments, and asks for accounts it lacks ✅
*2026-12-21*

**Opening files:** `read_email_attachment`, `read_outlook_attachment` and `read_drive_file` save the file in `files` (once per content) and put its id on the tool's result. `AttachedFiles` shows it to the model as it does for uploads, with the same limits: 4 MB, no locked PDFs, no Word or Excel. Before this, a price that was only in an attached receipt was invisible.

**Asking for an account:** `ask_to_connect` shows a card with a Connect button. It's a guided step with a `connector` field, so it needed no new event or table. Signing in returns to the case, and the card answers itself once the account is connected, which wakes the agent with its new tools.

**A trap the evals caught:** with the new tool, a follow-up sometimes asked to connect Gmail instead of writing the reminder. The prompt now says to assume no reply came if it can't check.

**Not tried on real accounts yet:** Outlook and Drive files, because neither is connected. Gmail was.

## D35 · An approval pauses one call, not the whole turn ✅
*2026-12-21*

**Decision:** LangChain's approval middleware now runs in `per_call` mode. Only the gated call waits; everything the agent called with it happens at once. Before, a "cancel the plan" step stayed hidden behind the email next to it. This replaces the workaround in D33.

**What had to change with it:**
- **Answering the step no longer costs you the draft.** Any new input starts a new turn, which withdraws a waiting draft. So a step's answer is `held` in the inbox until the approval is settled (`inbox.hold_or_release_step_answers`).
- **The agent remembers what ran.** LangGraph drops a paused step's finished results when a new turn starts, so `runner.unsaved_tool_results` carries them over.
- **A crash next to a paused call is still a crash.** `run_died_midway` now looks for any call that is neither done nor waiting.
- **No follow-up for an unsent email.** `schedule_follow_up` refuses while the email it was called with waits.
- **Subagents have no tools that act.** Deep Agents' built-in one would get every tool of the case agent, outside these approvals, so ours takes its name.

`tests/test_paused_calls.py` covers these, including workers that die in the middle.

**Measured:** `forgot_to_cancel` 1 in 3 → 8 of 8. The whole set 160/168 → 179/180, with four new website cases.

## D36 · The agent's browser runs at Kernel ✅
*2026-12-21*

**Decision:** the agent uses websites through a Chrome at Kernel. Vercel has no hosted browser, only Sandbox, where we'd run and secure one ourselves. Everything about Kernel is in `browser.py`, so it can be swapped. The agent reads a page as a text outline, which is cheaper than screenshots.

**What it may do alone:**

| | Ask | Auto | Full access |
|---|---|---|---|
| Open a page | asks | freely | freely |
| Click and type | freely | freely | freely |
| Press a button that sends, buys, cancels or deletes | asks | asks | freely |
| Fill in a password, code or card | never | never | never |

Code enforces this, not the prompt. `click` refuses a button whose words sound final. `press_final_button` presses only if the button and the site still match what you approved.

**Signing in:** the agent hands you the page (`hand_over_browser`, a guided step), you sign in on the live view, and it stays away until you answer. Kernel keeps the sign-in encrypted in one profile per user. "Forget logins" on the connectors page deletes it. Password and card fields are blanked before a page's text reaches us.

**Pressed at most once:** a press is written to the log before it happens. If the worker dies in between, the agent looks at the page instead of pressing again.

**One browser per user:** two would overwrite each other's sign-ins. Another case can take it over unless the first is running or waiting for you on that page.

**Risks we accept:**
- A final button with harmless words ("Continue") passes as a normal click.
- A page could trick the agent into typing case details into a form. It can't press "Submit" without you, except under full access, but some sites send what you type right away.
- Kernel's free plan is $5 a month of credit. A sleeping browser costs nothing; one you're watching costs about $0.48 an hour. When it's used up, the agent goes back to giving you steps.
- We don't get past "are you human" checks. The agent hands those to you.

## D37 · The browser shows next to the chat ✅
*2026-12-21*

**Decision:** the agent's browser is a panel to the right of the chat, not a view inside a card, so you can talk to the agent while you watch it. On a narrow screen it sits above the chat.

**When it's open:** it opens by itself when the agent goes to a website or needs you on one, and closes a minute after. If you hide or show it yourself, it stays that way until you leave the case.

**Protecting the credit:** a live view that's connected keeps the browser awake. So it disconnects when the panel closes, and when the tab has been in the background for two minutes, which leaves time to fetch a password.

**Reconnecting:** the live view sometimes fails to connect in Firefox. Kernel tells the page when that happens, and the panel tries again up to three times.

## D38 · Connecting apps is a pop-up, with its own address ✅
*2026-12-22*

**Decision:** the Connectors link opens a catalog over the page you're on: search, categories, and what's connected. A half-written message in a case is still there when you close it. Disconnecting is under "connected", away from the Connect buttons.

**How:** the pop-up is `/connectors`, through a Next.js intercepted route (`web/app/@modal`). Following a link inside the app opens the pop-up. Loading the address directly shows the same catalog as a page, which is where a sign-in comes back to. So no link and nothing in the backend had to change.

**Only apps the agent can use are listed.** Composio has many more, but each one needs its own read actions and tools (D25) before connecting it does anything.

## D39 · GitHub tests it, Vercel deploys it ✅
*2026-12-24*

**Decision:** Vercel is connected to the GitHub repo and deploys every push to `main`. GitHub Actions (`.github/workflows/ci.yml`) runs the tests on SQLite and Postgres, builds the web app, and scans for leaked secrets and vulnerable packages. Vercel's Deployment Checks hold a release until those pass.

**Migrations run in the production build** (`buildCommand` in `vercel.json`), before the new code is live. The tests may still be running then, and the old code keeps serving for a while. So a migration may only add things. Removing or renaming a column takes two releases: stop using it, then drop it.

**Previews get no secrets**, so a branch can't touch real data. Their pages load, but their API doesn't start. Giving previews a Neon branch of their own would fix that.

**Found while building this:** Alembic didn't know LangGraph's checkpoint tables, so an auto-generated migration on Postgres would have deleted them, and every paused run with them. `alembic/env.py` now ignores tables that aren't ours.

**Not chosen:** deploying from GitHub Actions (needs a Vercel token stored in GitHub, for little gain), and Blacksmith (faster machines for the same jobs, which take seconds).

## D40 · Signing in with WorkOS, through the API ✅
*2026-12-24*

**Decision:** FastAPI runs the WorkOS login and keeps the session in an encrypted cookie that page scripts can't read (`login.py`, `login_api.py`). The browser attaches it to every request, including the live stream and file links, which can't carry a login header. For that, the web app and the API must be one site: Vercel routes `/api`, and locally `next.config.ts` does. CORS is gone.

**Closed by default:** the check sits in front of all routes, and `OPEN_PATHS` lists the three exceptions. `tests/test_login.py` lists the API's own routes, tries each one signed out, and tries each one that takes an id as another person.

**Cases belong to a workspace.** Everyone gets their own on first sign-in. `cases.owner_id` stays and means *whose connected accounts the agent uses*: a user today, a workspace once companies have their own. `case_inbox.author_id` and `approvals.decided_by` record who did what.

**Invite-only**, from `INVITED_EMAILS`, checked on every request. Each person can start 100 runs a day, because runs cost money.

**Renewing a session:** WorkOS's access token lasts five minutes, and a page may send many requests just as it runs out. Tested against WorkOS: eight renewals at once all work.

**No login on your own machine:** without a WorkOS key everything belongs to one local user. The Vercel app refuses to start that way.

**Not chosen:** WorkOS's Next.js library, which would put Next.js between the browser and every request just to attach a token. And WorkOS organizations as workspaces: our own tables let one query check access and fetch the data.

## D41 · One Settings pop-up, opened from your name ✅
*2026-12-24*

**Decision:** connectors, appearance, the mode new cases start in and the playbooks live in one pop-up with an address per section (`/settings/connectors`). It replaces the `/connectors` pop-up of D38 and works the same way: a link inside the app opens it over the page you're on, and loading the address shows it as a page, which is where a connector's sign-in comes back to. The sidebar is left with cases only.

**Switching sections** replaces the address without a navigation (`useSettingsSection.ts`), so closing always goes back to the page behind it.

**Playbooks are shown as the agent reads them** (`GET /playbooks`). Only reading for now: saving your own version needs a table.

## D42 · You can rewrite a playbook, and a case keeps the one it started with ✅
*2026-12-24*

**Decision:** editing replaces the whole text for your workspace (`edited_playbooks`), with a reset to ours. An edited playbook no longer gets our improvements, so the row remembers which version of ours you last saw, and Settings says when it has changed.

**A case copies its playbooks when it starts,** into its own checkpoint (`runner.py`). Before, the agent read them from our files at any time, so a deploy or an edit could have changed the rules halfway through a dispute.

**What a playbook can't do:** switch off approvals. Those are enforced in code around the tools, not by asking the model.

**Not chosen:** adding your own notes under our text. Our updates would keep reaching you, but two sets of instructions can contradict each other, and the model would have to pick.

## D43 · Visitors see a landing page at / ✅
*2026-12-24*

**Decision:** without a login cookie, `/` shows the landing page (`/welcome`, `components/landing/`). With one, it shows the app. A rewrite in `next.config.ts` picks, so both stay static files and nobody sees the wrong one flash by first. The cookie being there only chooses a page; the API still checks every request.

**Any other address** still asks you to sign in and brings you back to it, and so does a sign-in that failed.

**What you type in the last box** is saved as the new case form's own draft in your browser, so it's waiting after you sign in. Nothing is sent before that.

**Copy rules:** say "you", say what happens in everyday words, and lead with who's in charge. No promises that it always works, no invented numbers or reviews, and the examples are marked as examples.

## D44 · Memory: facts about you that every case shares ✅
*2026-12-24*

**Decision:** one table, `remembered_facts`, one short sentence per row: "Your insurer is BlueCross." They belong to the workspace. You see, add, change and forget every one of them in Settings.

**What may be saved.** What you write yourself, the agent saves at once. What it read in an email, a document or on a page waits for your click. The model doesn't decide which it is: it has to quote you, and code checks that you typed those words in this case and that they hold every name and number in the fact (`memory.py`). Messages Recoup wrote for you from an email don't count. An unconfirmed fact is never shown to any agent, so a planted "remember that…" in an email can't get into other cases by itself.
- **The limit:** the check covers names and numbers, not meaning. A fact without any ("You like short emails") only has to share a word with your quote. That's why Settings shows the quote next to the fact.
- **Text you paste** into a message counts as yours. The agent is told not to treat it that way, but code can't tell.

**Old facts.** One that can change goes stale 90 days after you last confirmed it. `send_email` refuses a draft that uses it until you say it's still right, also under full access. Memory benchmarks point the same way: agents rarely notice by themselves that something they stored is out of date, so this isn't left to the prompt.

**Changed facts.** The new one ends the old one, which keeps its end date: a bill from April belongs to the insurer you had in April. A fact that can't change was simply wrong if it's replaced, so agents no longer hear the old one.

**Running cases** read memory fresh on every model call (`agent/remembered_facts.py`), and it's never written into the conversation. So a case that has run for weeks knows about a change, and forgetting works at once. Playbooks do the opposite on purpose (D42): those are rules, these are facts.

**Sending checks for the approval itself.** The pause skips a draft that `send_email` would refuse anyway. The first evals showed the hole: the agent confirmed an old fact and sent the email in one step, so the draft had a problem when the pause was decided and none when it was sent, and it went out unseen (in a simulation; it never reached production). Now `send_email` looks for your approval of exactly that email, unless you gave full access.

**On a draft,** words that came from memory are highlighted, with the fact and when you confirmed it.

**Never kept:** passwords, card numbers, social security numbers.

**Alternatives:** a vector database (nothing to search: at most 100 short facts, and the agent reads them all); LangGraph's store (no end dates, no confirmations, and a second place to delete from); a memory file the agent rewrites itself (no source per fact, and one bad rewrite loses everything).

## D45 · A case's details sit next to the conversation ✅
*2026-12-24*

**Decision:** a panel on the right of a case shows the money at stake, what's needed from you, what has happened and what's next. The bar above the chat, which held the agent's summary, is gone: it was far from where you answer, and it read like a note about you. While the agent's browser is open it takes the panel's place, and on a phone the details open from the top bar.

**The agent fills it in** with `update_case_status`: a summary written to you, one thing it needs from you, and the amount. The amount is a column on the case (`amount_cents`), because the page used to guess it from the first dollar figure in the title and got it wrong when that was a rounded number. What's needed from you is only in the event log, and your next message clears it.

**Alternatives:** joining the summary to the message box (closer to where you type, but it hides the money and the history).

## Open questions ❓
- **LangSmith Deployment:** still the comparison milestone (M19).
