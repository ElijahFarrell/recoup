"use client";

import { Skeleton } from "@/components/ui/skeleton";
import { useCaseAgents } from "@/hooks/useCaseAgents";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useNow } from "@/hooks/useNow";
import { formatMoney } from "@/lib/format";
import { ApiUnreachable } from "./ApiUnreachable";
import { ApprovalQueue } from "./ApprovalQueue";
import { CaseList } from "./CaseList";
import { ConnectGmailNotice } from "./ConnectGmailNotice";
import { FactProposals } from "./FactProposals";
import { Findings } from "./Findings";
import { GettingStarted } from "./GettingStarted";
import { PageHeader } from "./PageHeader";
import { StepList } from "./StepList";

export function HomeScreen() {
  const agents = useCaseAgents();
  const now = useNow();
  const waitingCount = agents.pendingApprovals.length + agents.pendingSteps.length;
  useDocumentTitle(waitingCount > 0 ? `${waitingCount} waiting on you` : undefined);

  return (
    <>
      <PageHeader title="Home" connection={agents.connection} />
      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
        {agents.isLoading ? (
          <LoadingCases />
        ) : agents.loadError && agents.digests.length === 0 ? (
          <ApiUnreachable />
        ) : agents.digests.length === 0 ? (
          <GettingStarted />
        ) : (
          <div className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-4 py-8">
            <MoneyLine inDispute={agents.moneyInDispute} recovered={agents.moneyRecovered} openCount={agents.openDigests.length} />
            {agents.openDigests.length > 0 && <ConnectGmailNotice />}
            <Findings />
            <FactProposals />
            <StepList steps={agents.pendingSteps} caseContexts={agents.caseContexts} />
            <ApprovalQueue
              pendingApprovals={agents.pendingApprovals}
              approvalOutcomes={agents.approvalOutcomes}
              caseContexts={agents.caseContexts}
              now={now}
              emptyMessage="Nothing needs you right now. Your agents keep working and ask before they send anything in your name."
            />
            <CaseList openDigests={agents.openDigests} finishedDigests={agents.finishedDigests} now={now} />
          </div>
        )}
      </div>
    </>
  );
}

function LoadingCases() {
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-4 px-4 py-8" role="status" aria-label="Loading your cases">
      <Skeleton className="h-6 w-64" />
      <Skeleton className="h-40 w-full" />
      <Skeleton className="h-16 w-full" />
      <Skeleton className="h-16 w-full" />
    </div>
  );
}

// One sentence about the money, in place of a dashboard.
function MoneyLine({ inDispute, recovered, openCount }: { inDispute: number | null; recovered: number | null; openCount: number }) {
  const openCases = `${openCount} open ${openCount === 1 ? "case" : "cases"}`;
  return (
    <p className="text-2xl font-medium tracking-tight text-balance">
      {inDispute !== null ? `${formatMoney(inDispute)} in dispute across ${openCases}.` : `${openCases}.`}
      {recovered !== null && ` ${formatMoney(recovered)} recovered so far.`}
    </p>
  );
}
