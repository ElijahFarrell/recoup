"use client";

import { SearchXIcon } from "lucide-react";
import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from "@/components/ui/message-scroller";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { useCaseAgent } from "@/hooks/useCaseAgent";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useNow } from "@/hooks/useNow";
import type { CaseDigest } from "@/lib/caseDigest";
import { DEV_TOOLS_ENABLED } from "@/lib/config";
import { AgentStatus } from "@/lib/constants";
import { formatMoney } from "@/lib/format";
import { ApiUnreachable } from "./ApiUnreachable";
import { ApprovalQueue } from "./ApprovalQueue";
import { Composer } from "./Composer";
import { NextStep } from "./NextStep";
import { PageHeader } from "./PageHeader";
import { SimulateEmailDialog } from "./SimulateEmailDialog";
import { StatusBadge } from "./StatusBadge";
import { Timeline } from "./Timeline";

export function CaseScreen({ caseId }: { caseId: string }) {
  const { digest, connection, isMissing, isUnreachable } = useCaseAgent(caseId);
  const now = useNow();
  useDocumentTitle(digest?.chaseCase.title);

  return (
    <>
      <PageHeader title={digest?.chaseCase.title ?? "Case"} connection={connection}>
        {digest && <StatusBadge status={digest.agentStatus} />}
      </PageHeader>
      {isMissing ? (
        <Empty>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <SearchXIcon />
            </EmptyMedia>
            <EmptyTitle>No such case</EmptyTitle>
            <EmptyDescription>There&apos;s no case with the id {caseId}. The link may be wrong.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : isUnreachable ? (
        <ApiUnreachable />
      ) : !digest ? (
        <div className="mx-auto flex w-full max-w-3xl flex-col gap-4 px-4 py-8" role="status" aria-label="Loading the case">
          <Skeleton className="h-5 w-2/3" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : (
        <>
          <CaseStanding digest={digest} now={now} />
          <MessageScrollerProvider autoScroll defaultScrollPosition="end">
            <MessageScroller className="flex-1">
              <MessageScrollerViewport>
                <MessageScrollerContent className="mx-auto w-full max-w-3xl px-4 py-6">
                  <Timeline entries={digest.timeline} now={now} />
                  <ApprovalQueue pendingApprovals={digest.pendingApprovals} approvalOutcomes={digest.approvalOutcomes} now={now} />
                </MessageScrollerContent>
              </MessageScrollerViewport>
              <MessageScrollerButton />
            </MessageScroller>
          </MessageScrollerProvider>
          <div className="mx-auto w-full max-w-3xl shrink-0 px-4 pb-4">
            <Composer caseId={caseId}>
              {DEV_TOOLS_ENABLED && <SimulateEmailDialog caseId={caseId} lastEmailSent={digest.lastEmailSent} />}
            </Composer>
          </div>
        </>
      )}
    </>
  );
}

// Where the case stands, always in view: the summary, what happens next, and the money.
function CaseStanding({ digest, now }: { digest: CaseDigest; now: number }) {
  const isWon = digest.agentStatus === AgentStatus.Won;
  return (
    <div className="shrink-0 border-b bg-muted/30">
      <div className="mx-auto flex w-full max-w-3xl flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-4 py-2.5 text-sm">
        {digest.summary && <p className="basis-full text-pretty">{digest.summary}</p>}
        <p className="text-muted-foreground">
          <NextStep digest={digest} now={now} showDaysUntil />
        </p>
        {digest.amountAtStake !== null && (
          <p className="text-muted-foreground">
            <span className="font-medium text-foreground tabular-nums">{formatMoney(digest.amountAtStake)}</span>{" "}
            {isWon ? "recovered" : "at stake"}
          </p>
        )}
      </div>
    </div>
  );
}
