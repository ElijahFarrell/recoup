import type { CaseDigest } from "@/lib/caseDigest";
import { AgentStatus, NEXT_STEP_LABELS } from "@/lib/constants";
import { formatDate, formatMoney } from "@/lib/format";
import { approvalQuestion } from "@/lib/timeline";
import { DeleteCaseButton } from "./DeleteCaseButton";
import { NextStep } from "./NextStep";

// Where the case stands: the money, what it needs from you, what has happened and what's next.
export function CaseDetails({ digest, now }: { digest: CaseDigest; now: number }) {
  const needs = [
    digest.neededFromYou,
    ...digest.pendingSteps.map((step) => step.title),
    ...digest.pendingApprovals.map((approval) => approvalQuestion(approval.actionRequests[0])),
  ].filter(Boolean);
  const hasNextStep = digest.agentStatus !== AgentStatus.WaitingOnYou && NEXT_STEP_LABELS[digest.agentStatus] !== undefined;

  return (
    <div className="flex flex-col gap-8">
      <dl className="flex flex-col gap-5 text-sm">
        {digest.amountAtStake !== null && (
          <Detail label={digest.agentStatus === AgentStatus.Won ? "Recovered" : "At stake"}>
            <span className="text-2xl font-medium tracking-tight tabular-nums">{formatMoney(digest.amountAtStake)}</span>
          </Detail>
        )}
        {needs.length > 0 && (
          <Detail label="Needed from you">
            <ul className="flex flex-col gap-1 font-medium">
              {needs.map((need, index) => (
                <li key={index}>{need}</li>
              ))}
            </ul>
          </Detail>
        )}
        {digest.summary && <Detail label="So far">{digest.summary}</Detail>}
        {hasNextStep && (
          <Detail label="What's next">
            <NextStep digest={digest} now={now} showDaysUntil />
          </Detail>
        )}
        <Detail label="Opened">
          <time dateTime={digest.recoupCase.created_at}>{formatDate(digest.recoupCase.created_at, now)}</time>
        </Detail>
      </dl>
      <DeleteCaseButton caseId={digest.recoupCase.id} />
    </div>
  );
}

function Detail({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-pretty wrap-break-word">{children}</dd>
    </div>
  );
}
