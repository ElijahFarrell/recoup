"use client";

import { useApprovalQueue } from "@/hooks/useApprovalQueue";
import type { ApprovalOutcome, PendingApproval } from "@/lib/caseDigest";
import { Hotkey } from "@/lib/constants";
import { draftRecipient, draftSubject } from "@/lib/timeline";
import { ApprovalLetter } from "./ApprovalLetter";
import { Kbd } from "./Kbd";
import styles from "./ApprovalQueue.module.css";

type CaseContext = { title: string; amountAtStake: number | null };

type ApprovalQueueProps = {
  pendingApprovals: PendingApproval[];
  approvalOutcomes: Record<string, ApprovalOutcome>;
  now: number;
  // On the home page each draft names its case; on a case page that's already obvious.
  caseContexts?: Record<string, CaseContext>;
  // Shown when nothing is waiting. Without it, an empty queue renders nothing.
  emptyMessage?: string;
};

export function ApprovalQueue({ pendingApprovals, approvalOutcomes, now, caseContexts, emptyMessage }: ApprovalQueueProps) {
  const queue = useApprovalQueue(pendingApprovals, approvalOutcomes);
  const { activeApproval } = queue;

  if (!activeApproval && !queue.noticeText && !emptyMessage) return null;

  return (
    <section className={styles.queue} aria-labelledby="waiting-on-you-heading" id="waiting-on-you">
      <div className={styles.heading}>
        <h2 id="waiting-on-you-heading">Waiting on you</h2>
        {queue.count > 1 && (
          <span className={styles.position}>
            <span className="tabular">
              {queue.position} of {queue.count}
            </span>
            <Kbd>{Hotkey.NextApproval}</Kbd>
            <Kbd>{Hotkey.PreviousApproval}</Kbd>
          </span>
        )}
      </div>

      <p className={styles.notice} role="status">
        {queue.noticeText}
      </p>

      {activeApproval ? (
        <ApprovalLetter
          key={activeApproval.approvalId}
          approval={activeApproval}
          caseContext={caseContexts?.[activeApproval.caseId]}
          pendingDecision={queue.pendingDecision}
          hasDecideError={queue.hasDecideError}
          isRejecting={queue.isRejecting}
          now={now}
          onApprove={queue.approve}
          onReject={queue.reject}
          onStartRejecting={queue.startRejecting}
          onStopRejecting={queue.stopRejecting}
        />
      ) : (
        emptyMessage && <p className={styles.empty}>{emptyMessage}</p>
      )}

      {queue.queuedApprovals.length > 0 && (
        <ul className={styles.upNext} aria-label="Also waiting on you">
          {queue.queuedApprovals.map((approval) => (
            <li key={approval.approvalId}>
              <button type="button" className={styles.upNextItem} onClick={() => queue.select(approval.approvalId)}>
                <span className={styles.upNextCase}>{caseContexts?.[approval.caseId]?.title ?? draftRecipient(approval)}</span>
                <span className={styles.upNextSubject}>{draftSubject(approval)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
