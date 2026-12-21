import { skipToken, useQuery } from "@tanstack/react-query";
import { queryKeys } from "@/lib/queryKeys";

// The reply the agent is writing right now, or "" when it isn't. useCaseEventStream fills this
// cache entry; there is nothing to fetch.
export function useLiveReply(caseId: string): string {
  return useQuery<string>({ queryKey: queryKeys.liveReply(caseId), queryFn: skipToken }).data ?? "";
}
