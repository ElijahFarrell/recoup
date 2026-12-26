// Everything the UI shows about a case agent, derived from the case row plus its event log.
//
// The event log is the source of truth: pending approvals are approval.requested events without
// a matching approval.decided, scheduled follow-ups are timer.scheduled events whose timer hasn't
// fired, and so on. Some of this would be cheaper as fields on the case.

import type { ActionRequest, RecoupCase, RecoupEvent, WordsFromMemory } from "./api";
import { firstDollarAmount } from "./caseText";
import {
  AGENT_STATUS_ORDER,
  AgentStatus,
  BROWSER_TOOLS,
  CaseStatus,
  type ConnectorName,
  Decision,
  EventKind,
  FINISHED_CASE_STATUSES,
  InputKind,
  InputSource,
  type LoginAsk,
  type SiteSource,
} from "./constants";
import { buildTimeline, type TimelineEntry } from "./timeline";

export type PendingApproval = {
  approvalId: string;
  caseId: string;
  actionRequests: ActionRequest[];
  fromMemory: WordsFromMemory[];
  isAddressFromWeb: boolean;
  replySubject: string | null;
  fromAddress: string | null;
  fromOptions: string[];
  requestedAt: string;
};

export type PendingStep = {
  stepId: string;
  caseId: string;
  title: string;
  instructions: string;
  url: string;
  textToPaste: string;
  connector?: ConnectorName;
  inBrowser: boolean;
  signIn?: SignIn;
};

// `siteFrom` is set when the agent has the site from a place anyone can write to.
export type SignIn = { site: string; asksFor: LoginAsk; siteFrom: SiteSource | null };

export type ApprovalOutcome = { decision: Decision; via: InputSource; decidedAt: string };

type FollowUp = { timerId: number; dueAt: string; reason: string };

export type CaseDigest = {
  recoupCase: RecoupCase;
  caseStatus: CaseStatus;
  summary: string;
  agentStatus: AgentStatus;
  amountAtStake: number | null;
  // What the agent asked you to tell or send it, or "" when nothing. Your answer clears it.
  neededFromYou: string;
  pendingApprovals: PendingApproval[];
  approvalOutcomes: Record<string, ApprovalOutcome>;
  pendingSteps: PendingStep[];
  // The agent is on a website right now.
  isBrowsing: boolean;
  // It has been on one, so there may still be a page to show.
  hasUsedBrowser: boolean;
  nextFollowUp: FollowUp | null;
  // When a case that ran out of allowance continues.
  pausedUntil: string | null;
  lastEmailSent: { to: string; subject: string } | null;
  timeline: TimelineEntry[];
  lastActivityAt: string;
};

export function digestCase(recoupCase: RecoupCase, events: RecoupEvent[]): CaseDigest {
  const pendingApprovals = new Map<string, PendingApproval>();
  const approvalOutcomes: Record<string, ApprovalOutcome> = {};
  const unansweredSteps = new Map<string, PendingStep>();
  const scheduledFollowUps = new Map<number, FollowUp>();
  const unfinishedInputIds = new Set<number>();
  let latestStatusEvent: { status: CaseStatus; summary: string; at: string } | null = null;
  let loggedAmount: number | null = null;
  let neededFromYou = "";
  let isRunning = false;
  let hasUsedBrowser = false;
  let hasLatestRunUsedBrowser = false;
  let lastRunFailed = false;
  let pausedUntil: string | null = null;
  let firstMessageText: string | undefined;
  let lastEmailSent: CaseDigest["lastEmailSent"] = null;
  let lastEmailSentSeq = 0;
  let lastEmailReceivedSeq = 0;

  for (const event of events) {
    switch (event.kind) {
      case EventKind.CaseStatusChanged:
        latestStatusEvent = { ...event.payload, at: event.created_at };
        loggedAmount = event.payload.amount_at_stake ?? loggedAmount;
        neededFromYou = event.payload.needed_from_user ?? "";
        break;
      case EventKind.InputReceived: {
        const input = event.payload;
        unfinishedInputIds.add(input.inbox_id);
        if (input.kind === InputKind.Message) {
          firstMessageText ??= input.text;
          neededFromYou = "";
        }
        if (input.kind === InputKind.EmailReceived) lastEmailReceivedSeq = event.seq;
        if (input.kind === InputKind.TimerFired && input.timer_id !== undefined) scheduledFollowUps.delete(input.timer_id);
        break;
      }
      case EventKind.RunStarted:
        isRunning = true;
        pausedUntil = null;
        hasLatestRunUsedBrowser = false;
        break;
      case EventKind.ToolCalled:
        hasLatestRunUsedBrowser ||= BROWSER_TOOLS.has(event.payload.name);
        hasUsedBrowser ||= hasLatestRunUsedBrowser;
        break;
      case EventKind.RunFinished:
      case EventKind.RunParked:
        isRunning = false;
        lastRunFailed = false;
        unfinishedInputIds.delete(event.payload.inbox_id);
        break;
      case EventKind.RunPaused:
        isRunning = false;
        lastRunFailed = false;
        pausedUntil = event.payload.renews_at;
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
          caseId: recoupCase.id,
          actionRequests: event.payload.action_requests,
          fromMemory: event.payload.from_memory ?? [],
          isAddressFromWeb: event.payload.address_from_web ?? false,
          replySubject: event.payload.reply_subject ?? null,
          fromAddress: event.payload.from_address ?? null,
          fromOptions: event.payload.from_options ?? [],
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
      case EventKind.ApprovalReplaced:
        pendingApprovals.delete(event.payload.approval_id);
        break;
      case EventKind.StepSuggested:
        unansweredSteps.set(event.payload.step_id, {
          stepId: event.payload.step_id,
          caseId: recoupCase.id,
          title: event.payload.title,
          instructions: event.payload.instructions,
          url: event.payload.url,
          textToPaste: event.payload.text_to_paste,
          connector: event.payload.connector,
          inBrowser: event.payload.in_browser ?? false,
          signIn: event.payload.sign_in && {
            site: event.payload.sign_in.site,
            asksFor: event.payload.sign_in.asks_for,
            siteFrom: event.payload.sign_in.site_from,
          },
        });
        break;
      case EventKind.StepFinished:
      case EventKind.StepReplaced:
        unansweredSteps.delete(event.payload.step_id);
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
    latestStatusEvent && latestStatusEvent.at >= recoupCase.updated_at ? latestStatusEvent : recoupCase;
  const caseStatus = statusSource.status;
  const summary = statusSource.summary;
  const nextFollowUp = [...scheduledFollowUps.values()].sort((first, second) => first.dueAt.localeCompare(second.dueAt))[0] ?? null;

  // A finished case has nothing left for the user to do.
  const isFinished = FINISHED_CASE_STATUSES.has(caseStatus);
  const pendingSteps = isFinished ? [] : [...unansweredSteps.values()];
  if (isFinished) neededFromYou = "";

  const agentStatus = deriveAgentStatus({
    caseStatus,
    needsUser: pendingApprovals.size > 0 || pendingSteps.length > 0 || (neededFromYou !== "" && !isRunning),
    isRunning,
    lastRunFailed,
    isPaused: pausedUntil !== null,
    hasQueuedInput: unfinishedInputIds.size > 0,
    hasFollowUp: nextFollowUp !== null,
    awaitingReply: lastEmailSentSeq > lastEmailReceivedSeq,
  });

  return {
    recoupCase,
    caseStatus,
    summary,
    agentStatus,
    neededFromYou,
    // Older cases have no amount of their own until their agent runs again.
    amountAtStake: loggedAmount ?? recoupCase.amount_at_stake ?? firstDollarAmount(recoupCase.title) ?? firstDollarAmount(firstMessageText),
    pendingApprovals: [...pendingApprovals.values()],
    approvalOutcomes,
    pendingSteps,
    isBrowsing: isRunning && hasLatestRunUsedBrowser,
    hasUsedBrowser,
    nextFollowUp,
    pausedUntil,
    lastEmailSent,
    timeline: buildTimeline(events),
    lastActivityAt: events.at(-1)?.created_at ?? recoupCase.created_at,
  };
}

function deriveAgentStatus(state: {
  caseStatus: CaseStatus;
  needsUser: boolean;
  isRunning: boolean;
  lastRunFailed: boolean;
  isPaused: boolean;
  hasQueuedInput: boolean;
  hasFollowUp: boolean;
  awaitingReply: boolean;
}): AgentStatus {
  if (state.needsUser) return AgentStatus.WaitingOnYou;
  if (state.isRunning) return AgentStatus.Working;
  if (state.isPaused) return AgentStatus.Paused;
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
