# Login and workspaces: the design

*2026-12-24. Signing in and personal workspaces are built (D40). Sharing is not.*

## Already decided

1. A case belongs to a **workspace**. Everyone gets a personal one automatically.
2. A connected account belongs to **either a person or a workspace**: your Gmail is yours, and
   `billing@acme.com` is the company's.
3. Your own account: only you approve what is sent from it. A company account: approvers that an
   admin picks.
4. We build for one person now. Companies come later, and the tables already have room for them.

## How signing in works

FastAPI owns the login. The web app only links to it.

1. The browser opens `/api/auth/login`, and FastAPI redirects to WorkOS.
2. WorkOS sends the person back to `/api/auth/callback` with a one-time code.
3. FastAPI swaps the code for a session, checks the email is on the invite list, and creates the
   person and their personal workspace if they're new.
4. The session goes into an encrypted cookie that JavaScript can't read.
5. Every API request reads the person from that cookie. No request ever says who it's from in its body.

**Why FastAPI and not Next.js:** every page gets its data from FastAPI, so that's where the check has
to be. A cookie also covers the live event stream and file links, which can't send a login header.
WorkOS's Python library supports these cookies. The alternative, WorkOS's Next.js library, would mean
passing every request, the stream included, through Next.js to attach a token.

**The worker has no login.** It runs after the person has gone, perhaps days later. It uses the
accounts recorded on the case, never a session.

**Local development:** without a WorkOS key, the API uses the dev user as it does today, so visitors
can run the repo without an account. On Vercel, a missing key stops the API from starting.

## What changes in the database

| Table | Change |
|---|---|
| `users` (new) | `id` (the WorkOS user id), `email`, `name`, `created_at` |
| `workspaces` (new) | `id`, `name`, `created_at` |
| `workspace_members` (new) | `workspace_id`, `user_id` |
| `cases` | add `workspace_id`: who can see it. `owner_id` keeps its name (a rename needs two releases, see D39) and means whose accounts it uses: a user id or a workspace id |
| `approvals` | add `decided_by`: who decided. Today only the interface is recorded |
| `case_inbox` | add `author_id`: who wrote it. Empty for timers and incoming email |

`findings.owner_id` means the same. A finding from your mailbox is yours alone; one from the
company mailbox is for the workspace. `files.owner_id` stays the person who uploaded the file.

**One column for "person or workspace"** works because the ids say which they are (`user_…`, `ws_…`),
and Composio and Kernel already file accounts under any id we give them. The cost: the database can't
check that the id exists, so our code must.

**Left for later, because adding them breaks nothing:** roles and approvers on `workspace_members`,
and private cases (a list of who can see one).

Workspaces are our own tables, not WorkOS organizations. Permission checks then happen in the same
database query as the data, and WorkOS only answers "who is this?".

**Your existing data:** a one-time script moves the dev user's cases, files and findings to your new
user id. Gmail and saved browser logins are stored by Composio and Kernel under the old id, so you
reconnect those once.

## Sharing a case safely (later)

"Only you can approve" isn't enough by itself. In a shared case that uses **your** accounts, a
teammate could otherwise:

- type "send it", which counts as pressing Approve
- switch the case to full access, so nothing asks
- tell the agent to search your mailbox, and read the results in the chat
- open the agent's browser, which is signed in as you

So:

- **Shared cases that use a personal account always run in Ask mode.** Reading and sending both wait
  for that person. Cases on a company account don't need this.
- "Send it", Approve, changing the mode and the browser panel work only for the owner.
- A teammate can still write to the case. That withdraws the waiting draft, as it does today.

## Before the Vercel login wall comes down

- [x] Every route needs a session, except login, callback and health. A test lists all routes and
      fails if a new one is left open.
- [x] A test signs in as person B and tries every route on person A's data. Each must return 404.
- [x] `/webhooks/email` is removed from the deployed API. It accepts any body today; it returns in
      M16 with a signature check.
- [x] Invite list only. Every case spends model credits.
- [x] A daily limit on runs per person.
- [x] Requests that change data are refused when they come from another site.
- [x] Security headers, including a content security policy that allows only the Kernel panel as a frame.
- [x] No keys in git history (full scan) and no known vulnerable packages.
- [x] Several requests refreshing an expired session at once don't sign the person out.
- [x] The daily job scans each connected person's mailbox, not only the dev user's.

You decide when the wall comes down.

**A risk that login doesn't fix:** an email the agent reads may contain instructions aimed at it. The
approval step is the defense, and full access gives it up knowingly (D31).

## Tests and deploys

Settled separately: see D39 in `decisions.md`.

## Order

1. Tests and deploys
2. Login and personal workspaces
3. The checklist above, then the wall comes down
4. Later: shared workspaces, with Slack
