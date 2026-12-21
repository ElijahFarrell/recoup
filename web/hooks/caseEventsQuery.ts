import { queryOptions, type QueryClient } from "@tanstack/react-query";
import { api, type RecoupEvent } from "@/lib/api";
import { appendNewEvents, lastSeqOf } from "@/lib/eventLog";
import { queryKeys } from "@/lib/queryKeys";

// While the API is unreachable and nothing has loaded yet, keep trying at this pace, so a page
// opened before `recoup serve` fills in by itself once the API is up.
export const RETRY_UNTIL_LOADED_MS = 5_000;

// A case's event log lives in the query cache under one key. Fetching is incremental: ask only
// for events after the last seq we hold. The SSE stream (useCaseEventStream) appends to the same
// cache entry, so the home list and the case page share one copy of each log.
export function caseEventsQueryOptions(queryClient: QueryClient, caseId: string) {
  const queryKey = queryKeys.caseEvents(caseId);
  return queryOptions({
    queryKey,
    queryFn: async () => {
      const newEvents = await api.fetchEventsAfter(caseId, lastSeqOf(queryClient.getQueryData<RecoupEvent[]>(queryKey)));
      // Read the cache again: the SSE stream may have appended while this request was in flight.
      return appendNewEvents(queryClient.getQueryData<RecoupEvent[]>(queryKey), newEvents);
    },
  });
}
