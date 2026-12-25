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
import { DEV_TOOLS_ENABLED } from "@/lib/config";
import { ApiUnreachable } from "./ApiUnreachable";
import { ApprovalQueue } from "./ApprovalQueue";
import { BrowserPanel } from "./BrowserPanel";
import { CaseDetails } from "./CaseDetails";
import { CaseDetailsButton } from "./CaseDetailsButton";
import { Composer } from "./Composer";
import { FactProposals } from "./FactProposals";
import { LiveReply } from "./LiveReply";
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
        {digest && (
          <CaseDetailsButton className={browserPanel.isOpen ? undefined : "lg:hidden"}>
            <CaseDetails digest={digest} now={now} />
          </CaseDetailsButton>
        )}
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
        // On a wide screen the details are on the right, and the browser takes their place while it's open.
        // On a narrow one the browser sits above the chat, and the details open from the top bar.
        <div className="flex min-h-0 flex-1 flex-col-reverse lg:flex-row">
          <div className="flex min-h-0 min-w-0 flex-1 flex-col">
            <MessageScrollerProvider autoScroll defaultScrollPosition="end">
              <MessageScroller className="flex-1">
                <MessageScrollerViewport>
                  <MessageScrollerContent className="mx-auto w-full max-w-3xl px-4 py-6">
                    <Timeline entries={digest.timeline} now={now} ratedCaseId={caseId} />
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
          {browserPanel.isOpen ? (
            <BrowserPanel caseId={caseId} stepId={browserPanel.stepId} onHide={browserPanel.hide} />
          ) : (
            <aside aria-label="Case details" className="w-72 shrink-0 overflow-y-auto border-l bg-muted/30 p-5 max-lg:hidden">
              <CaseDetails digest={digest} now={now} />
            </aside>
          )}
        </div>
      )}
    </>
  );
}
