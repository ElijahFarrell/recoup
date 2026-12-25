# Backend requests from the web UI

The web UI works on today's API. It derives everything below from the event log and the case list,
and each request here makes that cheaper, more exact or less guessy. Each entry has the endpoint
or field, its shape, why the UI wants it, and what the UI does without it.

These are API and event shapes, so they're one-way doors: none of them is built, and the owner
decides. Requests are listed most useful first.

## 1. A cross-case event stream

```
GET /events?after=<cursor>             (SSE, the dev user's cases only)
  id:    <global cursor, e.g. event_log.id>
  event: <kind>
  data:  { ...same event dict as /cases/{id}/events... }
```

**Why:** the home page shows every case agent live, but SSE is per case, and browsers allow
only about 6 open connections per host on HTTP/1.1. So home polls instead: `GET /cases` plus
`GET /cases/{id}/events?after=<last seq>&follow=false` for each case, every 4 seconds (every 60
seconds for won or closed cases). With one stream that resumes with `Last-Event-ID`, home would
be as live as a case page, at one connection.

**Without it:** polling, as above (`web/hooks/useCaseAgents.ts`).

## 2. Cross-case pending approvals

```
GET /approvals?status=pending
  → [Approval, ...]   (same shape as GET /cases/{id}/approvals, oldest first)
```

**Why:** "Waiting on you" is the user's main job, and today the UI finds pending approvals by
replaying every case's log (`approval.requested` without a matching `approval.decided`).

**Without it:** derived from events (`web/lib/caseDigest.ts`). That's exact, but it means
loading every case's full history on the home page.

## 3. Summary fields on each case

Add to `case_to_dict` (so to `GET /cases` and `GET /cases/{id}`):

```jsonc
{
  "last_event_seq": 42,                       // lets the home page skip cases with nothing new
  "pending_approval_count": 1,
  "next_timer_due_at": "2026-12-27T15:00:00Z", // earliest scheduled timer, or null
  "next_timer_reason": "Check whether Acme removed the duplicate charge",
  "running": false                             // a worker holds the lease and is mid-run
}
```

**Why:** these drive each home row's status ("Waiting on you", "Follow-up scheduled", "Working")
and its "what happens next" column ("Follows up Dec 27"). `last_event_seq` alone would cut the
home page's polling to one request when nothing changed.

**Without it:** derived from events. Timers are matched to `input.received` (kind
`timer_fired`, `timer_id`) to tell which already fired. "Working" means a `run.started` with no
`run.finished`, `run.parked` or `run.failed` after it, so a worker that crashed mid-run looks
like it's still working until the run is retried.

## 4. Money at stake on a case

**`amount_at_stake` is built** (D45), in dollars. `amount_recovered` isn't: a won case shows the amount that was at stake.

```jsonc
{
  "amount_at_stake": { "amount_cents": 34000, "currency": "USD" },  // or null
  "amount_recovered": { "amount_cents": 34000, "currency": "USD" }  // or null
}
```

Set by the agent through a tool (for example `update_case_status(..., amount_at_stake_cents=...)`),
from amounts it found in the user's own inputs, never guessed (D12's "no invented numbers").

**Why:** each row and the home summary line show the money involved ("$1,081 in dispute across 5
open cases. $35 recovered so far.").

**Without it:** for cases from before D45, the UI takes the first dollar amount in the case title, or
else in the first message (`web/lib/caseText.ts`).

## 5. A case stage

```jsonc
{ "stage": "drafting" | "awaiting_approval" | "sent" | "awaiting_reply" | "following_up" | "resolved" }
```

**Why:** the agent knows where a dispute stands better than the UI can infer. `status` (open,
waiting, won…) is coarse; a stage would let rows say "Sent, waiting for Acme" from the agent's
own understanding.

**Without it:** the UI combines `status`, pending approvals, timers and whether the last
outbound email is newer than the last inbound one.

## 6. Richer event payloads

| Event | Add | Why |
|---|---|---|
| `approval.decided` | `message` (the rejection note) | The timeline shows your note under "Rejected". Today it's read from the `input.received` (kind `approval_decision`) event right after it. |
| `email.queued`, `email.sent` | `approval_id` (or `tool_call_id`) and `body` | Link a sent email to the draft you approved, and show what actually went out. |
| `timer.fired` (new event) | `{ timer_id, reason }` | Today the UI infers a fired timer from `input.received` with kind `timer_fired`. |
| `run.started` | `attempt` | Tell a first run from a retry after a crash ("Trying again"). |

## 7. Decide is compare-and-set (Milestone 8): in progress

`POST /approvals/{id}` returns **409** when the approval isn't pending anymore. The backend work
in `src/recoup/approvals.py` is underway; nothing more is needed from the UI side.

**How the UI uses it:** a 409 hides the draft and says "Already approved from the terminal.
Your decision wasn't applied." (who decided comes from the `approval.decided` event). A draft
decided elsewhere while you're looking at it disappears with "Approved from the terminal."
