# Build-it-yourself milestones

The scaffold runs end to end, but it's naive in exactly the places that make persistent agents hard. Each milestone below has a red test waiting in `tests/milestones/`. Make it green without breaking the main suite. When one goes green, remove its `pytestmark = pytest.mark.milestone` line so it joins the main suite (M1–M10 have all graduated: Part 4 is next).

```bash
uv run pytest                                          # main suite: green from the start
uv run pytest -m milestone                             # every milestone: red until you build it
uv run pytest tests/milestones/test_m01_lease_expiry.py -m milestone   # one at a time
```

They're ordered so each builds on the last. Every one has an "interview angle": the question it prepares you for.

---

## Part 1 · Leases: who may run a case

### M1 · Lease expiry and takeover ✅
**Where:** `leases.claim_next_case` · **Test:** `test_m01_lease_expiry.py`

Right now a worker that dies holding a lease strands its case forever. Let a claim also take cases whose `lease_expires_at` is in the past, and bump `lease_version` on every claim (already done; keep it).

Done when a crashed worker's case is picked up within one lease period.
**Interview angle:** "How do you detect a dead worker without a coordinator?" (Leases expire. No heartbeat → no lease, and no separate reaper process.)

### M2 · Heartbeats ✅
**Where:** `leases.heartbeat`, `worker.Worker._run_pending_inputs` · **Test:** `test_m02_heartbeat.py`

A run can outlast a 30s lease, for example with a slow model call or a long subagent. Extend the lease while running (a background thread, or between graph steps). Only extend a lease you still hold (same owner and version), and raise `LeaseLost` if you don't.

Done when a 2-minute run keeps its case and a run that lost its lease finds out.
**Interview angle:** lease length vs. heartbeat interval vs. failover time. What's the tradeoff?

### M3 · Fencing tokens ✅
**Where:** `leases.assert_lease_held` (it's called everywhere already) · **Test:** `test_m03_fencing.py`

The zombie problem: W1 freezes, its lease expires, W2 takes over, and then W1 wakes up and writes. Make `assert_lease_held` check `(lease_owner, lease_version)` inside the caller's transaction, and raise `LeaseLost` on mismatch. Writes then fail for the stale worker.

Done when a superseded claim can't mark inputs done or queue emails.
**Interview angle:** "Why isn't a lock enough?" (Kleppmann's fencing token argument.)

---

## Part 2 · Replays: exactly-once on top of at-least-once

LangGraph resumes at the *step* level, so after a crash any tool in the interrupted step runs again. Each of these milestones makes one kind of write safe to repeat.

### M4 · Idempotent outbox ✅
**Where:** `outbox.queue_email`, `models.OutboxMessage` + a migration · **Test:** `test_m04_idempotent_outbox.py`

Same `idempotency_key` → same row, and no second `email.queued` event. Back it with a unique constraint and handle the conflict (`ON CONFLICT DO NOTHING` then select, or catch `IntegrityError`).

**Interview angle:** "How do you make an agent's side effects exactly-once?" (You don't. You make them idempotent and call it effectively-once.)

### M5 · Resume a crashed run instead of re-sending its input ✅
**Where:** `runner.run_input` · **Test:** `test_m05_resume_after_crash.py`

After a crash, the input is retried and its message reaches the agent twice. Before sending an input, check `graph.get_state(config)`. If `.next` is non-empty and the pending tasks have no interrupts, the last run never finished: resume it with `stream(None, ...)`, and only then process the input.

Watch out: a run parked on an approval also has `.next` set. Tell the two apart by `state.tasks[*].interrupts`.
**Interview angle:** the difference between a run that's *paused* and one that *died*.

### M6 · Event dedupe ✅
**Where:** `events.append_event`, `models.Event` + a migration · **Test:** `test_m06_event_dedupe.py`

The runner already passes dedupe keys (`tool_result:<tool_call_id>`, `message:<id>`). Honor them: same key for the same case → return the existing event. Add a unique index on `(case_id, dedupe_key)`, which allows multiple NULLs.

### M9 · Replay-safe timers ✅
**Where:** `timers.schedule_timer` · **Test:** `test_m09_replay_safe_timers.py`

Same idea as M4, for `schedule_follow_up`. (Numbered 9 because it's quick once M4 is done.)

---

## Part 3 · Failure you can see

### M7 · Relay retries ✅
**Where:** `outbox.deliver_pending` · **Test:** `test_m07_relay_failures.py`

A provider timeout currently crashes the relay and blocks every email behind it. Catch errors per row: count attempts, keep the row pending, emit `email.send_failed`, and after `MAX_SEND_ATTEMPTS` mark it `failed` and the case `needs_attention`.

Stretch goal: claim rows before sending (`status = 'sending'` with a lease) so two relays can't pick the same one.

### M8 · Approval races ✅
**Where:** `approvals.decide` · **Test:** `test_m08_approval_race.py`

You tap Approve on your phone while the CLI sends Reject. Make the decision a compare-and-set on `status = 'pending'`; the loser gets `ApprovalAlreadyDecided`, which the API already turns into a 409. Exactly one resume gets queued.

**Interview angle:** several interfaces sharing one thread: who wins, and how does the loser find out?

### M10 · Poison inputs ✅
**Where:** `inbox.mark_input_failed`, `leases.claim_next_case` · **Test:** `test_m10_poison_inputs.py`

Back off between retries (a `not_before` column the claim respects, doubling each time). When an input goes dead, set the case to `needs_attention` and emit `input.dead_lettered`, so it shows up in the UI.

---

## Part 4 · Beyond the tests

No red tests for these; write your own first. Roughly in order:

| # | Milestone | Notes |
|---|---|---|
| M11 | **Postgres** | `uv sync --extra postgres`, docker-compose Postgres, `DATABASE_URL` / `CHECKPOINT_URL`. Add `FOR UPDATE SKIP LOCKED` to the claim. Run the suite against both databases. |
| M12 | **Chaos script** | Spawn 3 workers, open 20 cases, `kill -9` a random worker every few seconds. Assert: every case finishes, no email sent twice, every event `seq` is gap-free. This is your demo. |
| M13 | **Input while parked** | An email arrives while the case waits on an approval. What happens today? Pick a policy (queue behind the approval, or cancel the approval and re-plan) and implement it. Compare with LangSmith's double-texting options (enqueue, reject, interrupt, rollback). |
| M14 | **Token streaming** | Add `stream_mode="messages"` and stream tokens as ephemeral SSE events (not stored in the log). Why must they not be stored? |
| M15 | **WorkOS AuthKit** | Login in the Next.js app; the API verifies the session; `owner_id` = WorkOS user id; replace `DEV_USER_ID`. |
| M16 | **Composio Gmail** | `ComposioEmailConnector` for sending; the `GMAIL_NEW_GMAIL_MESSAGE` trigger → `/webhooks/email` with signature check, dedupe on message id, and a Gmail thread → case mapping. |
| M17 | **Composio read tools** | Inbox search and thread reading for the agent, per `user_id`. Never give it a sending tool. |
| M18 | **Evals** | See below. |
| M19 | **LangSmith Deployment** | Deploy the same graph via `langgraph.json`. Move `Database` out of the run context first (it isn't serializable). Then fill in the comparison table in `architecture.html` from experience. |
| M20 | **Deploy** | Web on Vercel. Backend: choose a host (see the open questions in `decisions.md`). |
| M21 | **Sandbox** | Run the bill-auditor's arithmetic in a sandbox (LangSmithSandbox backend) rather than trusting the model's math. |

---

## M18 · Evals: a first sketch

Evals for a persistent agent split into two layers:

1. **Deterministic checks (pytest, every commit).** These are properties that must hold on every run, given a scripted or recorded model:
   - nothing is sent without approval;
   - every send is followed by a scheduled follow-up;
   - **no invented numbers:** every dollar amount and date in a drafted email appears in the case's inputs or documents. That's a regex plus a set lookup, and the most valuable check here.
2. **Model-quality evals (LangSmith datasets and experiments, run on demand with the real model).**
   - **Scenarios:** a dataset of cases (bill + EOB fixture + inbound emails over time), each with the expected outcome: which discrepancy, which recipient, whether the case should be escalated.
   - **Trajectory:** did it call `bill-auditor` when it had a bill and an EOB? Did it read `/case/facts.md` before acting?
   - **LLM-as-judge** for the email itself: accurate, specific, polite, asks for one concrete action, not legal advice.
   - **Multi-turn simulation:** replay a scenario's events over "time" (fire timers, inject replies) and grade the whole case, not one turn.

Start with layer 1; it costs nothing and catches the scariest failures.
