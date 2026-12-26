import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError } from "@/lib/api";
import type { ApprovalOutcome, PendingApproval } from "@/lib/caseDigest";
import { DECISION_NOTICES, Decision, DecisionNoticeReason, Hotkey } from "@/lib/constants";
import { useDecideApproval } from "./useCaseMutations";
import { useHotkeys } from "./useHotkeys";

const CONFLICT = 409;
const NOTICE_VISIBLE_MS = 8_000;

type DecisionNotice = { approvalId: string; reason: DecisionNoticeReason; decision?: Decision };

// The "waiting on you" queue: one draft in front at a time, decided with buttons or A / R, with
// J / K to move through the rest.
//
// Decisions are optimistic but honest. Once the server accepts one (202), the draft leaves the
// queue right away. A 409 means someone else decided first, and the notice says who and how,
// from the event log. A draft that disappears without our click was decided elsewhere (the CLI,
// another tab), and the notice says so too.
export function useApprovalQueue(pendingApprovals: PendingApproval[], approvalOutcomes: Record<string, ApprovalOutcome>) {
  const decideApproval = useDecideApproval();
  const [settledApprovalIds, setSettledApprovalIds] = useState<ReadonlySet<string>>(new Set());
  const [selectedApprovalId, setSelectedApprovalId] = useState<string | null>(null);
  const [isRejecting, setIsRejecting] = useState(false);
  const [pickedFrom, setPickedFrom] = useState<Record<string, string>>({}); // by approval, where you changed it
  const [notice, setNotice] = useState<DecisionNotice | null>(null);

  const visibleApprovals = useMemo(
    () => pendingApprovals.filter((approval) => !settledApprovalIds.has(approval.approvalId)),
    [pendingApprovals, settledApprovalIds],
  );
  const activeApproval = visibleApprovals.find((approval) => approval.approvalId === selectedApprovalId) ?? visibleApprovals[0] ?? null;
  const activeIndex = activeApproval ? visibleApprovals.indexOf(activeApproval) : -1;

  // Notice drafts that left the queue without our decision.
  const previousApprovalsRef = useRef(visibleApprovals);
  useEffect(() => {
    const stillVisibleIds = new Set(visibleApprovals.map((approval) => approval.approvalId));
    const decidedElsewhere = previousApprovalsRef.current.find(
      (approval) => !stillVisibleIds.has(approval.approvalId) && !settledApprovalIds.has(approval.approvalId),
    );
    previousApprovalsRef.current = visibleApprovals;
    if (decidedElsewhere) setNotice({ approvalId: decidedElsewhere.approvalId, reason: DecisionNoticeReason.Elsewhere });
  }, [visibleApprovals, settledApprovalIds]);

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(null), NOTICE_VISIBLE_MS);
    return () => clearTimeout(timer);
  }, [notice]);

  const settle = (approvalId: string, nextNotice: DecisionNotice) => {
    setSettledApprovalIds((previous) => new Set(previous).add(approvalId));
    setIsRejecting(false);
    setNotice(nextNotice);
  };

  const decide = (decision: Decision, note?: string) => {
    if (!activeApproval || decideApproval.isPending) return;
    const { approvalId, caseId } = activeApproval;
    decideApproval.mutate(
      { approvalId, caseId, decision, note, fromAddress: decision === Decision.Approve ? pickedFrom[approvalId] : undefined },
      {
        onSuccess: () => settle(approvalId, { approvalId, reason: DecisionNoticeReason.Yours, decision }),
        onError: (error) => {
          if (error instanceof ApiError && error.status === CONFLICT) {
            settle(approvalId, { approvalId, reason: DecisionNoticeReason.Conflict });
          }
        },
      },
    );
  };

  const moveBy = (offset: number) => {
    if (visibleApprovals.length < 2) return;
    const nextIndex = (activeIndex + offset + visibleApprovals.length) % visibleApprovals.length;
    setSelectedApprovalId(visibleApprovals[nextIndex].approvalId);
    setIsRejecting(false);
    decideApproval.reset();
  };

  const selectNext = () => moveBy(1);
  const selectPrevious = () => moveBy(-1);

  useHotkeys(
    {
      [Hotkey.Approve]: () => decide(Decision.Approve),
      [Hotkey.Reject]: () => setIsRejecting(true),
      [Hotkey.NextApproval]: selectNext,
      [Hotkey.PreviousApproval]: selectPrevious,
    },
    activeApproval !== null && !isRejecting,
  );

  const noticeOutcome = notice ? approvalOutcomes[notice.approvalId] : undefined;
  const noticeText = notice ? DECISION_NOTICES[notice.reason](notice.decision ?? noticeOutcome?.decision, noticeOutcome?.via) : "";

  // A failure other than a conflict keeps the draft in place, with the error under it.
  const failedOnActiveDraft =
    decideApproval.isError &&
    decideApproval.variables?.approvalId === activeApproval?.approvalId &&
    !(decideApproval.error instanceof ApiError && decideApproval.error.status === CONFLICT);

  return {
    activeApproval,
    fromAddress: activeApproval && (pickedFrom[activeApproval.approvalId] ?? activeApproval.fromAddress),
    pickFrom: (address: string) => activeApproval && setPickedFrom((previous) => ({ ...previous, [activeApproval.approvalId]: address })),
    position: activeIndex + 1,
    count: visibleApprovals.length,
    pendingDecision: decideApproval.isPending ? decideApproval.variables?.decision : undefined,
    hasDecideError: failedOnActiveDraft,
    isRejecting,
    noticeText,
    approve: () => decide(Decision.Approve),
    reject: (note: string) => decide(Decision.Reject, note),
    startRejecting: () => setIsRejecting(true),
    stopRejecting: () => setIsRejecting(false),
    selectNext,
    selectPrevious,
  };
}
