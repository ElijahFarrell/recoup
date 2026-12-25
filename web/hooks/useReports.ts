import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { api, type RecoupEvent } from "@/lib/api";
import { EventKind } from "@/lib/constants";
import { queryKeys } from "@/lib/queryKeys";
import { buildTimeline } from "@/lib/timeline";

export function useReports() {
  return useQuery({ queryKey: queryKeys.reports, queryFn: api.listReports });
}

// The copy stops at the rated answer, in the middle of a run. Without an end, it would look as if
// the agent were still working.
function endLastRun(events: RecoupEvent[]): RecoupEvent[] {
  const lastRun = events.findLast((event) => event.kind === EventKind.RunStarted);
  if (!lastRun) return events;
  const end: RecoupEvent = { ...events[events.length - 1], seq: events.length + 1, kind: EventKind.RunFinished, payload: { inbox_id: lastRun.payload.inbox_id } };
  return [...events, end];
}

export function useReport(reportId: string) {
  const { data: report, isError } = useQuery({ queryKey: queryKeys.report(reportId), queryFn: () => api.getReport(reportId) });
  const timeline = useMemo(() => (report?.events ? buildTimeline(endLastRun(report.events)) : null), [report?.events]);
  return { report, timeline, isError };
}
