import { useQueries, useQuery, useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { useMemo } from "react";
import { api, type ChaseCase, type ChaseEvent } from "@/lib/api";
import { compareDigests, digestCase, type ApprovalOutcome, type CaseDigest } from "@/lib/caseDigest";
import { AgentStatus, CaseStatus, ConnectionStatus, FINISHED_AGENT_STATUSES } from "@/lib/constants";
import { EMPTY_EVENT_LOG } from "@/lib/eventLog";
import { queryKeys } from "@/lib/queryKeys";
import { caseEventsQueryOptions } from "./caseEventsQuery";

// The home page has no single stream to follow (SSE is per case, and browsers allow only ~6
// open connections per host), so it polls: the case list, plus each case's new events since
// the last seq it holds. A cross-case stream would replace this (see BACKEND_REQUESTS.md).
const OPEN_CASE_POLL_MS = 4_000;
const FINISHED_CASE_POLL_MS = 60_000;
const FINISHED_CASE_STATUSES: ReadonlySet<CaseStatus> = new Set([CaseStatus.Won, CaseStatus.Lost, CaseStatus.Closed]);
const EMPTY_CASES: ChaseCase[] = [];

// Defined once, outside the hook, so useQueries can keep the combined result stable.
function pickEventLogs(results: UseQueryResult<ChaseEvent[]>[]): ChaseEvent[][] {
  return results.map((result) => result.data ?? EMPTY_EVENT_LOG);
}

function connectionFrom(casesQuery: UseQueryResult<unknown>): ConnectionStatus {
  if (casesQuery.fetchStatus === "paused") return ConnectionStatus.Offline;
  if (casesQuery.failureCount > 0) return casesQuery.isError ? ConnectionStatus.Offline : ConnectionStatus.Reconnecting;
  return casesQuery.isSuccess ? ConnectionStatus.Live : ConnectionStatus.Connecting;
}

export function useCaseAgents() {
  const queryClient = useQueryClient();
  const casesQuery = useQuery({ queryKey: queryKeys.cases, queryFn: api.listCases, refetchInterval: OPEN_CASE_POLL_MS });
  const cases = casesQuery.data ?? EMPTY_CASES;

  const eventLogs = useQueries({
    queries: cases.map((chaseCase) => ({
      ...caseEventsQueryOptions(queryClient, chaseCase.id),
      refetchInterval: FINISHED_CASE_STATUSES.has(chaseCase.status) ? FINISHED_CASE_POLL_MS : OPEN_CASE_POLL_MS,
    })),
    combine: pickEventLogs,
  });

  const digests = useMemo(
    () => cases.map((chaseCase, index) => digestCase(chaseCase, eventLogs[index] ?? EMPTY_EVENT_LOG)).sort(compareDigests),
    [cases, eventLogs],
  );

  // A stable list matters here: the approval queue watches it to notice decisions made elsewhere.
  const pendingApprovals = useMemo(
    () =>
      digests
        .flatMap((digest) => digest.pendingApprovals)
        .sort((first, second) => first.requestedAt.localeCompare(second.requestedAt)),
    [digests],
  );

  const approvalOutcomes = useMemo(
    (): Record<string, ApprovalOutcome> => Object.assign({}, ...digests.map((digest) => digest.approvalOutcomes)),
    [digests],
  );

  // What the approval queue shows above each draft: which case it's for, and what's at stake.
  const caseContexts = Object.fromEntries(
    digests.map((digest) => [digest.chaseCase.id, { title: digest.chaseCase.title, amountAtStake: digest.amountAtStake }]),
  );

  const openDigests = digests.filter((digest) => !FINISHED_AGENT_STATUSES.has(digest.agentStatus));
  const finishedDigests = digests.filter((digest) => FINISHED_AGENT_STATUSES.has(digest.agentStatus));

  return {
    digests,
    moneyInDispute: sumAmounts(openDigests),
    moneyRecovered: sumAmounts(finishedDigests.filter((digest) => digest.agentStatus === AgentStatus.Won)),
    openDigests,
    finishedDigests,
    pendingApprovals,
    approvalOutcomes,
    caseContexts,
    connection: connectionFrom(casesQuery),
    isLoading: casesQuery.isPending,
    loadError: casesQuery.error,
  };
}

// Only cases whose amount we know count; null when none do.
function sumAmounts(digests: CaseDigest[]): number | null {
  const amounts = digests.map((digest) => digest.amountAtStake).filter((amount) => amount !== null);
  return amounts.length > 0 ? amounts.reduce((total, amount) => total + amount, 0) : null;
}
