import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo } from "react";
import { api, ApiError, type RecoupCase } from "@/lib/api";
import { digestCase } from "@/lib/caseDigest";
import { queryKeys } from "@/lib/queryKeys";
import { RETRY_UNTIL_LOADED_MS } from "./caseEventsQuery";
import { useCaseEventStream } from "./useCaseEventStream";

function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.isNotFound;
}

// One case agent for its page: the case row, its live event log and everything derived from them.
export function useCaseAgent(caseId: string) {
  const queryClient = useQueryClient();
  const caseQuery = useQuery({
    queryKey: queryKeys.case(caseId),
    queryFn: () => api.getCase(caseId),
    // Coming from the home list, show the row we already have while the fresh one loads.
    initialData: () => queryClient.getQueryData<RecoupCase[]>(queryKeys.cases)?.find((recoupCase) => recoupCase.id === caseId),
    initialDataUpdatedAt: () => queryClient.getQueryState(queryKeys.cases)?.dataUpdatedAt,
    refetchInterval: (query) => (query.state.status === "error" && !isNotFound(query.state.error) ? RETRY_UNTIL_LOADED_MS : false),
  });
  const { events, connection } = useCaseEventStream(caseId);

  // The expensive part: one pass over the whole event log, including the timeline.
  const digest = useMemo(() => (caseQuery.data ? digestCase(caseQuery.data, events) : null), [caseQuery.data, events]);

  return {
    digest,
    connection,
    isMissing: isNotFound(caseQuery.error),
    isUnreachable: caseQuery.isError && !isNotFound(caseQuery.error) && !caseQuery.data,
  };
}
