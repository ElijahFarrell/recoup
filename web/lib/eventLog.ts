// A case's event log as the client holds it: events in seq order, without gaps or repeats.
//
// The server's seq is gap-free and streamed in order, so anything at or below the last seq we
// hold is a repeat (a replayed backlog, or an SSE event we already fetched) and is dropped.

import type { RecoupEvent } from "./api";

export const EMPTY_EVENT_LOG: RecoupEvent[] = [];

export function lastSeqOf(events: RecoupEvent[] | undefined): number {
  return events?.at(-1)?.seq ?? 0;
}

export function appendNewEvents(existing: RecoupEvent[] | undefined, incoming: RecoupEvent[]): RecoupEvent[] {
  const current = existing ?? EMPTY_EVENT_LOG;
  const lastSeq = lastSeqOf(current);
  const newEvents = incoming.filter((event) => event.seq > lastSeq);
  // Keep the same array when nothing changed, so queries and memos see no update.
  return newEvents.length > 0 ? [...current, ...newEvents] : current;
}
