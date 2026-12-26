"use client";

import { ChevronLeftIcon, ChevronRightIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useApprovalQueue } from "@/hooks/useApprovalQueue";
import type { ApprovalOutcome, PendingApproval } from "@/lib/caseDigest";
import { ApprovalCard } from "./ApprovalCard";

type CaseContext = { title: string; amountAtStake: number | null };

type ApprovalQueueProps = {
  pendingApprovals: PendingApproval[];
  approvalOutcomes: Record<string, ApprovalOutcome>;
  now: number;
  // On the home page each draft names its case; on a case page that's already obvious.
  caseContexts?: Record<string, CaseContext>;
  // Shown when nothing is waiting. Without it, an empty queue renders nothing.
  emptyMessage?: string;
  // Brings back the browser panel, while it's hidden.
  onShowBrowser?: () => void;
};

export function ApprovalQueue({ pendingApprovals, approvalOutcomes, now, caseContexts, emptyMessage, onShowBrowser }: ApprovalQueueProps) {
  const queue = useApprovalQueue(pendingApprovals, approvalOutcomes);
  const { activeApproval } = queue;

  if (!activeApproval && !queue.noticeText && !emptyMessage) return null;

  return (
    <section className="flex flex-col gap-3" aria-label="Waiting on you">
      {(activeApproval || emptyMessage) && (
        <div className="flex h-7 items-center justify-between">
          <h2 className="text-sm font-medium text-muted-foreground">Waiting on you</h2>
          {queue.count > 1 && (
            <div className="flex items-center gap-1 text-sm text-muted-foreground tabular-nums">
              {queue.position} of {queue.count}
              <Button variant="ghost" size="icon-sm" onClick={queue.selectPrevious} aria-label="Previous draft" title="Previous draft (K)">
                <ChevronLeftIcon />
              </Button>
              <Button variant="ghost" size="icon-sm" onClick={queue.selectNext} aria-label="Next draft" title="Next draft (J)">
                <ChevronRightIcon />
              </Button>
            </div>
          )}
        </div>
      )}

      <p className="text-sm text-muted-foreground empty:hidden" role="status">
        {queue.noticeText}
      </p>

      {activeApproval ? (
        <ApprovalCard
          key={activeApproval.approvalId}
          approval={activeApproval}
          caseContext={caseContexts?.[activeApproval.caseId]}
          pendingDecision={queue.pendingDecision}
          hasDecideError={queue.hasDecideError}
          isRejecting={queue.isRejecting}
          now={now}
          fromAddress={queue.fromAddress}
          onPickFrom={queue.pickFrom}
          onApprove={queue.approve}
          onReject={queue.reject}
          onStartRejecting={queue.startRejecting}
          onStopRejecting={queue.stopRejecting}
          onShowBrowser={onShowBrowser}
        />
      ) : (
        emptyMessage && <p className="text-sm text-muted-foreground">{emptyMessage}</p>
      )}
    </section>
  );
}
