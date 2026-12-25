import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { type AgentTypingEvent, caseEventStreamUrl, type RecoupEvent } from "@/lib/api";
import { ALL_EVENT_KINDS, ConnectionStatus, EventKind, LiveEventKind, MEMORY_TOOLS } from "@/lib/constants";
import { appendNewEvents, EMPTY_EVENT_LOG, lastSeqOf } from "@/lib/eventLog";
import { queryKeys } from "@/lib/queryKeys";
import { caseEventsQueryOptions, RETRY_UNTIL_LOADED_MS } from "./caseEventsQuery";

const FIRST_RETRY_DELAY_MS = 1_000;
const MAX_RETRY_DELAY_MS = 30_000;

// A case's event log, kept live over SSE.
//
// 1. Load the backlog into the query cache (instant if the home page already has it).
// 2. Open an EventSource from the last seq we hold and append each event to the same cache entry.
// 3. On a dropped connection the browser reconnects by itself and sends Last-Event-ID, so the
//    server resumes where we left off. If the browser gives up (an HTTP error closes the stream),
//    reconnect ourselves with backoff, again from the last seq we hold.
//
// The reply being written right now arrives on the same stream but isn't part of the log. It
// goes in its own cache entry (see useLiveReply), so each new word re-renders only that reply.
export function useCaseEventStream(caseId: string): { events: RecoupEvent[]; connection: ConnectionStatus } {
  const queryClient = useQueryClient();
  const eventsQuery = useQuery({
    ...caseEventsQueryOptions(queryClient, caseId),
    // Once the backlog is in, the stream keeps it current; until then, keep asking.
    refetchInterval: (query) => (query.state.data === undefined ? RETRY_UNTIL_LOADED_MS : false),
  });
  const [streamStatus, setStreamStatus] = useState<ConnectionStatus>(ConnectionStatus.Connecting);
  const hasBacklog = eventsQuery.data !== undefined;

  useEffect(() => {
    if (!hasBacklog) return;
    const eventsKey = queryKeys.caseEvents(caseId);
    const setLiveReply = (text: string) => queryClient.setQueryData(queryKeys.liveReply(caseId), text);
    let source: EventSource | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    let retryDelayMs = FIRST_RETRY_DELAY_MS;

    const appendEvent = (message: MessageEvent<string>) => {
      const event = JSON.parse(message.data) as RecoupEvent;
      queryClient.setQueryData<RecoupEvent[]>(eventsKey, (existing) => appendNewEvents(existing, [event]));
      if (event.kind === EventKind.AgentMessage) setLiveReply("");
      if (event.kind === EventKind.ToolResult && MEMORY_TOOLS.has(event.payload.name)) {
        void queryClient.invalidateQueries({ queryKey: queryKeys.memory });
      }
      // Sorting renames the case and may open others. The mode can change in another window.
      if (event.kind === EventKind.CaseSorted || event.kind === EventKind.CaseModeChanged) {
        void queryClient.invalidateQueries({ queryKey: queryKeys.case(caseId) });
        void queryClient.invalidateQueries({ queryKey: queryKeys.cases });
      }
    };

    const connect = () => {
      const stream = new EventSource(caseEventStreamUrl(caseId, lastSeqOf(queryClient.getQueryData<RecoupEvent[]>(eventsKey))));
      source = stream;
      stream.onopen = () => {
        setStreamStatus(ConnectionStatus.Live);
        retryDelayMs = FIRST_RETRY_DELAY_MS;
        setLiveReply(""); // whatever was being written before a drop may be finished or abandoned
      };
      stream.onerror = () => {
        setStreamStatus(navigator.onLine ? ConnectionStatus.Reconnecting : ConnectionStatus.Offline);
        if (stream.readyState !== EventSource.CLOSED) return;
        retryTimer = setTimeout(connect, retryDelayMs);
        retryDelayMs = Math.min(retryDelayMs * 2, MAX_RETRY_DELAY_MS);
      };
      for (const kind of ALL_EVENT_KINDS) stream.addEventListener(kind, appendEvent);
      stream.addEventListener(LiveEventKind.AgentTyping, (message: MessageEvent<string>) =>
        setLiveReply((JSON.parse(message.data) as AgentTypingEvent).payload.text),
      );
    };

    // Nobody is reading a hidden tab, so don't hold a server connection open for it. Coming back
    // reconnects from the last seq we hold, so nothing is missed.
    const followVisibility = () => {
      clearTimeout(retryTimer);
      source?.close();
      if (!document.hidden) connect();
    };

    followVisibility();
    document.addEventListener("visibilitychange", followVisibility);
    return () => {
      document.removeEventListener("visibilitychange", followVisibility);
      clearTimeout(retryTimer);
      source?.close();
      setLiveReply("");
    };
  }, [caseId, hasBacklog, queryClient]);

  const connection = hasBacklog
    ? streamStatus
    : eventsQuery.isError
      ? ConnectionStatus.Offline
      : eventsQuery.failureCount > 0
        ? ConnectionStatus.Reconnecting
        : ConnectionStatus.Connecting;

  return { events: eventsQuery.data ?? EMPTY_EVENT_LOG, connection };
}
