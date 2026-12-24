# Recoup: rules for working in this repo

Recoup is a learning project. The owner learns by making the design decisions and reading the code, not by writing most of it. So every change should be easy to read, and every non-obvious choice should be explained in code comments or `docs/decisions.md`.

## Decisions
- **Ask before any one-way door.** Ask the owner first about anything with long-term impact that's costly to undo:
  - schema or migration shape;
  - public API or event shapes;
  - new infrastructure or a hosted service;
  - auth or data-ownership models;
  - a new core dependency.

  Present the options with tradeoffs and a recommendation. Two-way doors (internal refactors, naming, file layout) don't need a question; mention them in the summary.
- Record each decided design choice as a new entry in `docs/decisions.md`. Don't rewrite old entries.

## Code
- **No free strings.** Statuses, kinds, sources, event names and decision types are `StrEnum`s, defined once. Human-facing text that maps from them (labels, descriptions) lives in one dict keyed by the enum, so a rename or relabel is a one-line change.
  - Python: the enums are in `src/recoup/constants.py`.
  - Frontend: the mirror is `web/lib/constants.ts`.
  - Strings that are data, such as an email body or a user's message, are fine.
- **Reduce complexity.** Prefer fewer moving parts, one obvious way to do each thing, and small functions with descriptive names. When touching code, look for something to delete or simplify. Don't add abstractions, options or layers that nothing uses yet.
- Use descriptive variable names.
- Keep it tidy: no dead code, no commented-out code, no speculative TODOs. Milestone hints in docstrings are the exception: they're intentional.

## Frontend (`web/`)
- **Separate hooks from page logic.** Pages and components compose and render. Data fetching, SSE subscriptions and derived state live in hooks (`web/hooks/`), and API calls in `web/lib/`.
- **Use TanStack Query (`useQuery`/`useMutation`) for server state:** case lists, case details, approvals. SSE events update the query cache, so the UI has one source of truth. Don't hand-roll fetch-plus-`useState` caches.
- **`useMemo`/`useCallback` only where they help:** expensive derivations (turning the event log into a timeline, for example) or stable references passed to memoized children and effect dependencies. Don't memoize trivial values.
- **Build UI from shadcn/ui** (`web/components/ui/`, added with `npx shadcn@latest add <name>`) and Tailwind classes. Don't hand-write a control or a CSS file for something it already has, and keep edits out of `components/ui/`.
- Event kinds, statuses and their labels come from `web/lib/constants.ts`, never inline strings.

## Workflow
- **Git:** don't commit, push or open PRs unless the owner asks.
- **Repos:** don't clone repos without asking.
- **Tests:** `uv run pytest` must stay green. Milestone tests live in `tests/milestones/`. When one passes, remove its `milestone` marker so it graduates into the main suite.
- **APIs:** check current Deep Agents, LangGraph and LangChain APIs against the installed source in `.venv`, not from memory.
