import type { CaseDigest } from "@/lib/caseDigest";
import { AgentStatus, FOLLOW_UP_OVERDUE_LABEL, NEXT_STEP_LABELS } from "@/lib/constants";
import { formatDate, formatDaysUntil } from "@/lib/format";

// What the agent does next, and when: "Follows up Dec 27", "Waiting for a reply".
export function NextStep({ digest, now, showDaysUntil = false }: { digest: CaseDigest; now: number; showDaysUntil?: boolean }) {
  const { agentStatus, nextFollowUp } = digest;
  const label = NEXT_STEP_LABELS[agentStatus];
  if (!label) return null;

  if (agentStatus !== AgentStatus.FollowUpScheduled || !nextFollowUp) return <>{label}</>;
  if (new Date(nextFollowUp.dueAt).getTime() <= now) return <>{FOLLOW_UP_OVERDUE_LABEL}</>;

  const daysUntil = formatDaysUntil(nextFollowUp.dueAt, now);
  return (
    <>
      {label}{" "}
      <time dateTime={nextFollowUp.dueAt} title={nextFollowUp.reason || daysUntil}>
        {formatDate(nextFollowUp.dueAt, now)}
      </time>
      {showDaysUntil && `, ${daysUntil}`}
    </>
  );
}
