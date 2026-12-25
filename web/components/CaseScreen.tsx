"use client";

import { GlobeIcon, SearchXIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from "@/components/ui/message-scroller";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { useBrowserPanel } from "@/hooks/useBrowserPanel";
import { useCaseAgent } from "@/hooks/useCaseAgent";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useNow } from "@/hooks/useNow";
import type { CaseDigest } from "@/lib/caseDigest";
import { DEV_TOOLS_ENABLED } from "@/lib/config";
import { AgentStatus } from "@/lib/constants";
import { formatMoney } from "@/lib/format";
import { ApiUnreachable } from "./ApiUnreachable";
import { ApprovalQueue } from "./ApprovalQueue";
import { BrowserPanel } from "./BrowserPanel";
import { Composer } from "./Composer";
import { FactProposals } from "./FactProposals";
import { LiveReply } from "./LiveReply";
import { NextStep } from "./NextStep";
import { PageHeader } from "./PageHeader";
import { SimulateEmailDialog } from "./SimulateEmailDialog";
import { StepList } from "./StepList";
import { StatusBadge } from "./StatusBadge";
import { Timeline } from "./Timeline";

export function CaseScreen({ caseId }: { caseId: string }) {
  const { digest, connection, isMissing, isUnreachable } = useCaseAgent(caseId);
  const browserPanel = useBrowserPanel(digest);
  const now = useNow();
  useDocumentTitle(digest?.recoupCase.title);

  return (
    <>
      <PageHeader title={digest?.recoupCase.title ?? "Case"} connection={connection}>
        {digest && <StatusBadge status={digest.agentStatus} />}
        {browserPanel.show && (
          <Button variant="ghost" size="sm" onClick={browserPanel.show}>
            <GlobeIcon />
            Show browser
          </Button>
        )}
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
        // On a wide screen the browser is on the right. On a narrow one it sits above the chat.
        <div className="flex min-h-0 flex-1 flex-col-reverse lg:flex-row">
          <div className="flex min-h-0 min-w-0 flex-1 flex-col">
            <CaseStanding digest={digest} now={now} />
            <MessageScrollerProvider autoScroll defaultScrollPosition="end">
              <MessageScroller className="flex-1">
                <MessageScrollerViewport>
                  <MessageScrollerContent className="mx-auto w-full max-w-3xl px-4 py-6">
                    <Timeline entries={digest.timeline} now={now} />
                    <LiveReply caseId={caseId} />
                    <StepList steps={digest.pendingSteps} onShowBrowser={browserPanel.show} />
                    <FactProposals caseId={caseId} />
                    <ApprovalQueue pendingApprovals={digest.pendingApprovals} approvalOutcomes={digest.approvalOutcomes} now={now} />
                  </MessageScrollerContent>
                </MessageScrollerViewport>
                <MessageScrollerButton />
              </MessageScroller>
            </MessageScrollerProvider>
            <div className="mx-auto w-full max-w-3xl shrink-0 px-4 pb-4">
              <Composer
                caseId={caseId}
                mode={digest.recoupCase.mode}
                isAgentWaiting={digest.pendingApprovals.length + digest.pendingSteps.length > 0}
              >
                {DEV_TOOLS_ENABLED && <SimulateEmailDialog caseId={caseId} lastEmailSent={digest.lastEmailSent} />}
              </Composer>
            </div>
          </div>
          {browserPanel.isOpen && <BrowserPanel caseId={caseId} stepId={browserPanel.stepId} onHide={browserPanel.hide} />}
        </div>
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
