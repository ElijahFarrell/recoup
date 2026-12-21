// Everything the UI shows about a case agent, derived from the case row plus its event log.
//
// The event log is the source of truth: pending approvals are approval.requested events without
// a matching approval.decided, scheduled follow-ups are timer.scheduled events whose timer hasn't
// fired, and so on. Some of this would be cheaper as fields on the case (see BACKEND_REQUESTS.md).

import type { ActionRequest, ChaseCase, ChaseEvent } from "./api";
import { firstDollarAmount } from "./caseText";
import {
  AGENT_STATUS_ORDER,
  AgentStatus,
  CaseStatus,
  Decision,
  EventKind,
  InputKind,
  InputSource,
} from "./constants";
import { buildTimeline, type TimelineEntry } from "./timeline";

export type PendingApproval = {
  approvalId: string;
  caseId: string;
  actionRequests: ActionRequest[];
  requestedAt: string;
};

export type ApprovalOutcome = { decision: Decision; via: InputSource; decidedAt: string };

type FollowUp = { timerId: number; dueAt: string; reason: string };

export type CaseDigest = {
  chaseCase: ChaseCase;
  caseStatus: CaseStatus;
  summary: string;
  agentStatus: AgentStatus;
  amountAtStake: number | null;
  pendingApprovals: PendingApproval[];
  approvalOutcomes: Record<string, ApprovalOutcome>;
  nextFollowUp: FollowUp | null;
  lastEmailSent: { to: string; subject: string } | null;
  timeline: TimelineEntry[];
  lastActivityAt: string;
};

export function digestCase(chaseCase: ChaseCase, events: ChaseEvent[]): CaseDigest {
  const pendingApprovals = new Map<string, PendingApproval>();
  const approvalOutcomes: Record<string, ApprovalOutcome> = {};
  const scheduledFollowUps = new Map<number, FollowUp>();
  const unfinishedInputIds = new Set<number>();
  let latestStatusEvent: { status: CaseStatus; summary: string; at: string } | null = null;
  let isRunning = false;
  let lastRunFailed = false;
  let firstMessageText: string | undefined;
  let lastEmailSent: CaseDigest["lastEmailSent"] = null;
  let lastEmailSentSeq = 0;
  let lastEmailReceivedSeq = 0;

  for (const event of events) {
    switch (event.kind) {
      case EventKind.CaseStatusChanged:
        latestStatusEvent = { ...event.payload, at: event.created_at };
        break;
      case EventKind.InputReceived: {
        const input = event.payload;
        unfinishedInputIds.add(input.inbox_id);
        if (input.kind === InputKind.Message) firstMessageText ??= input.text;
        if (input.kind === InputKind.EmailReceived) lastEmailReceivedSeq = event.seq;
        if (input.kind === InputKind.TimerFired && input.timer_id !== undefined) scheduledFollowUps.delete(input.timer_id);
        break;
      }
      case EventKind.RunStarted:
        isRunning = true;
        break;
      case EventKind.RunFinished:
      case EventKind.RunParked:
        isRunning = false;
        lastRunFailed = false;
        unfinishedInputIds.delete(event.payload.inbox_id);
        break;
      case EventKind.RunFailed:
        isRunning = false;
        lastRunFailed = true;
        break;
      case EventKind.InputDeadLettered:
        unfinishedInputIds.delete(event.payload.inbox_id);
        lastRunFailed = true;
        break;
      case EventKind.ApprovalRequested:
        pendingApprovals.set(event.payload.approval_id, {
          approvalId: event.payload.approval_id,
          caseId: chaseCase.id,
          actionRequests: event.payload.action_requests,
          requestedAt: event.created_at,
        });
        break;
      case EventKind.ApprovalDecided:
        pendingApprovals.delete(event.payload.approval_id);
        approvalOutcomes[event.payload.approval_id] = {
          decision: event.payload.decision,
          via: event.payload.via,
          decidedAt: event.created_at,
        };
        break;
      case EventKind.EmailSent:
        lastEmailSent = { to: event.payload.to, subject: event.payload.subject };
        lastEmailSentSeq = event.seq;
        break;
      case EventKind.TimerScheduled:
        scheduledFollowUps.set(event.payload.timer_id, {
          timerId: event.payload.timer_id,
          dueAt: event.payload.due_at,
          reason: event.payload.reason ?? "",
        });
        break;
    }
  }

  // Whichever is newer wins: the case row (refetched now and then) or the live status event.
  const statusSource: { status: CaseStatus; summary: string } =
    latestStatusEvent && latestStatusEvent.at >= chaseCase.updated_at ? latestStatusEvent : chaseCase;
  const caseStatus = statusSource.status;
  const summary = statusSource.summary;
  const nextFollowUp = [...scheduledFollowUps.values()].sort((first, second) => first.dueAt.localeCompare(second.dueAt))[0] ?? null;

  const agentStatus = deriveAgentStatus({
    caseStatus,
    hasPendingApproval: pendingApprovals.size > 0,
    isRunning,
    lastRunFailed,
    hasQueuedInput: unfinishedInputIds.size > 0,
    hasFollowUp: nextFollowUp !== null,
    awaitingReply: lastEmailSentSeq > lastEmailReceivedSeq,
  });

  return {
    chaseCase,
    caseStatus,
    summary,
    agentStatus,
    amountAtStake: firstDollarAmount(chaseCase.title) ?? firstDollarAmount(firstMessageText),
    pendingApprovals: [...pendingApprovals.values()],
    approvalOutcomes,
    nextFollowUp,
    lastEmailSent,
    timeline: buildTimeline(events),
    lastActivityAt: events.at(-1)?.created_at ?? chaseCase.created_at,
  };
}

function deriveAgentStatus(state: {
  caseStatus: CaseStatus;
  hasPendingApproval: boolean;
  isRunning: boolean;
  lastRunFailed: boolean;
  hasQueuedInput: boolean;
  hasFollowUp: boolean;
  awaitingReply: boolean;
}): AgentStatus {
  if (state.hasPendingApproval) return AgentStatus.WaitingOnYou;
  if (state.isRunning) return AgentStatus.Working;
  if (state.lastRunFailed || state.caseStatus === CaseStatus.NeedsAttention) return AgentStatus.NeedsAttention;
  if (state.hasQueuedInput) return AgentStatus.Queued;
  if (state.caseStatus === CaseStatus.Won) return AgentStatus.Won;
  if (state.caseStatus === CaseStatus.Lost || state.caseStatus === CaseStatus.Closed) return AgentStatus.Closed;
  if (state.hasFollowUp) return AgentStatus.FollowUpScheduled;
  if (state.caseStatus === CaseStatus.Waiting || state.awaitingReply) return AgentStatus.WaitingOnThem;
  return AgentStatus.Idle;
}

// Home list order: by status (what needs you first), then the soonest follow-up, then the most
// recently active.
export function compareDigests(first: CaseDigest, second: CaseDigest): number {
  const byStatus = AGENT_STATUS_ORDER.indexOf(first.agentStatus) - AGENT_STATUS_ORDER.indexOf(second.agentStatus);
  if (byStatus !== 0) return byStatus;
  if (first.nextFollowUp && second.nextFollowUp) return first.nextFollowUp.dueAt.localeCompare(second.nextFollowUp.dueAt);
  return second.lastActivityAt.localeCompare(first.lastActivityAt);
}
