// Every status, kind and source the web app reads or shows, defined once.
//
// The wire values mirror the backend's StrEnums in src/chase/constants.py: change them there
// and here together. Human labels live in one map per enum, so a relabel is a one-line change.
// Each enum is an `as const` object plus a union type of its values, under the same name.

type ValueOf<T> = T[keyof T];

// ---------------------------------------------------------------------------------------------
// Wire values (mirrors of the backend)
// ---------------------------------------------------------------------------------------------

export const EventKind = {
  CaseCreated: "case.created",
  CaseStatusChanged: "case.status_changed",
  InputReceived: "input.received",
  InputDeadLettered: "input.dead_lettered",
  RunStarted: "run.started",
  RunParked: "run.parked",
  RunFinished: "run.finished",
  RunFailed: "run.failed",
  AgentMessage: "agent.message",
  ToolCalled: "tool.called",
  ToolResult: "tool.result",
  ApprovalRequested: "approval.requested",
  ApprovalDecided: "approval.decided",
  EmailQueued: "email.queued",
  EmailSent: "email.sent",
  EmailSendFailed: "email.send_failed",
  TimerScheduled: "timer.scheduled",
} as const;
export type EventKind = ValueOf<typeof EventKind>;

// EventSource only delivers named events to listeners registered for that name.
export const ALL_EVENT_KINDS: EventKind[] = Object.values(EventKind);

export const CaseStatus = {
  Open: "open",
  Waiting: "waiting",
  Won: "won",
  Lost: "lost",
  Closed: "closed",
  NeedsAttention: "needs_attention",
} as const;
export type CaseStatus = ValueOf<typeof CaseStatus>;

export const InputKind = {
  Message: "message",
  EmailReceived: "email_received",
  TimerFired: "timer_fired",
  ApprovalDecision: "approval_decision",
} as const;
export type InputKind = ValueOf<typeof InputKind>;

export const InputSource = {
  Api: "api",
  Web: "web",
  Cli: "cli",
  Email: "email",
  Scheduler: "scheduler",
  Test: "test",
} as const;
export type InputSource = ValueOf<typeof InputSource>;

export const ApprovalStatus = {
  Pending: "pending",
  Approved: "approved",
  Rejected: "rejected",
} as const;
export type ApprovalStatus = ValueOf<typeof ApprovalStatus>;

export const Decision = {
  Approve: "approve",
  Reject: "reject",
} as const;
export type Decision = ValueOf<typeof Decision>;

// Tool names the agent can call: Chase's own (src/chase/agent/tools.py) and Deep Agents'
// built-ins. Anything else falls back to a humanized tool name.
export const AgentTool = {
  SendEmail: "send_email",
  ScheduleFollowUp: "schedule_follow_up",
  UpdateCaseStatus: "update_case_status",
  GetCaseOverview: "get_case_overview",
  WriteTodos: "write_todos",
  ListFiles: "ls",
  ReadFile: "read_file",
  WriteFile: "write_file",
  EditFile: "edit_file",
  Glob: "glob",
  Grep: "grep",
  Task: "task",
} as const;
export type AgentTool = ValueOf<typeof AgentTool>;

// Tools whose effect gets its own timeline entry (a draft, a follow-up, a status change),
// so the step list doesn't repeat them.
export const TOOLS_WITH_OWN_ENTRY: ReadonlySet<string> = new Set([
  AgentTool.SendEmail,
  AgentTool.ScheduleFollowUp,
  AgentTool.UpdateCaseStatus,
]);

// Runs from before the playbook moved into the prompt read it from this virtual folder. Their
// events are still in the log.
export const SKILLS_PATH_PREFIX = "/skills/";

// ---------------------------------------------------------------------------------------------
// Web-only values
// ---------------------------------------------------------------------------------------------

// What a case agent is doing, derived from the event log (lib/caseDigest.ts). Listed in the
// order the home list sorts them: what needs the user first, finished cases last.
export const AgentStatus = {
  WaitingOnYou: "waiting_on_you",
  NeedsAttention: "needs_attention",
  Working: "working",
  Queued: "queued",
  FollowUpScheduled: "follow_up_scheduled",
  WaitingOnThem: "waiting_on_them",
  Idle: "idle",
  Won: "won",
  Closed: "closed",
} as const;
export type AgentStatus = ValueOf<typeof AgentStatus>;

export const AGENT_STATUS_ORDER: AgentStatus[] = Object.values(AgentStatus);

export const FINISHED_AGENT_STATUSES: ReadonlySet<AgentStatus> = new Set([AgentStatus.Won, AgentStatus.Closed]);

export const ConnectionStatus = {
  Connecting: "connecting",
  Live: "live",
  Reconnecting: "reconnecting",
  Offline: "offline",
} as const;
export type ConnectionStatus = ValueOf<typeof ConnectionStatus>;

export const TimelineEntryKind = {
  CaseOpened: "case_opened",
  UserMessage: "user_message",
  EmailReceived: "email_received",
  FollowUpDue: "follow_up_due",
  AgentWork: "agent_work",
  AgentMessage: "agent_message",
  DraftReady: "draft_ready",
  Decision: "decision",
  EmailSent: "email_sent",
  EmailFailed: "email_failed",
  FollowUpScheduled: "follow_up_scheduled",
  StatusChanged: "status_changed",
  Problem: "problem",
} as const;
export type TimelineEntryKind = ValueOf<typeof TimelineEntryKind>;

export const AgentWorkState = {
  InProgress: "in_progress",
  Done: "done",
  Failed: "failed",
} as const;
export type AgentWorkState = ValueOf<typeof AgentWorkState>;

// Why a decision notice appears above the approval queue.
export const DecisionNoticeReason = {
  Yours: "yours", // you decided it here
  Conflict: "conflict", // you tried, but it had already been decided (409)
  Elsewhere: "elsewhere", // it was decided from another interface while you watched
} as const;
export type DecisionNoticeReason = ValueOf<typeof DecisionNoticeReason>;

export const Hotkey = {
  Approve: "a",
  Reject: "r",
  NextApproval: "j",
  PreviousApproval: "k",
  NewCase: "n",
  TellAgent: "t",
} as const;
export type Hotkey = ValueOf<typeof Hotkey>;

export const STORAGE_KEYS = {
  theme: "chase:theme",
  newCaseDraft: "chase:draft:new-case",
  caseMessageDraft: (caseId: string) => `chase:draft:${caseId}`,
};

// ---------------------------------------------------------------------------------------------
// Human labels
// ---------------------------------------------------------------------------------------------

export const AGENT_STATUS_LABELS: Record<AgentStatus, string> = {
  [AgentStatus.WaitingOnYou]: "Waiting on you",
  [AgentStatus.NeedsAttention]: "Needs attention",
  [AgentStatus.Working]: "Working",
  [AgentStatus.Queued]: "Queued",
  [AgentStatus.FollowUpScheduled]: "Follow-up scheduled",
  [AgentStatus.WaitingOnThem]: "Waiting on them",
  [AgentStatus.Idle]: "Idle",
  [AgentStatus.Won]: "Won",
  [AgentStatus.Closed]: "Closed",
};

// "What happens next" for statuses where that adds something to the status itself. A
// follow-up adds its date after the label.
export const NEXT_STEP_LABELS: Partial<Record<AgentStatus, string>> = {
  [AgentStatus.WaitingOnYou]: "Sends when you approve",
  [AgentStatus.Queued]: "Starts when a worker is free",
  [AgentStatus.FollowUpScheduled]: "Follows up",
  [AgentStatus.WaitingOnThem]: "Picks up when they reply",
  [AgentStatus.Idle]: "Nothing scheduled",
};

export const FOLLOW_UP_OVERDUE_LABEL = "Follow-up due now";

export const CASE_STATUS_LABELS: Record<CaseStatus, string> = {
  [CaseStatus.Open]: "open",
  [CaseStatus.Waiting]: "waiting",
  [CaseStatus.Won]: "won",
  [CaseStatus.Lost]: "lost",
  [CaseStatus.Closed]: "closed",
  [CaseStatus.NeedsAttention]: "needs attention",
};

export const INPUT_SOURCE_LABELS: Record<InputSource, string> = {
  [InputSource.Api]: "via the API",
  [InputSource.Web]: "from the web",
  [InputSource.Cli]: "from the terminal",
  [InputSource.Email]: "by email",
  [InputSource.Scheduler]: "on schedule",
  [InputSource.Test]: "from a test",
};

export const DECISION_LABELS: Record<Decision, string> = {
  [Decision.Approve]: "Approved",
  [Decision.Reject]: "Rejected",
};

export const DECISION_ACTION_LABELS: Record<Decision, string> = {
  [Decision.Approve]: "Approve and send",
  [Decision.Reject]: "Reject",
};

export const DECISION_PENDING_LABELS: Record<Decision, string> = {
  [Decision.Approve]: "Approving…",
  [Decision.Reject]: "Rejecting…",
};

const DECISION_RESULTS: Record<Decision, string> = {
  [Decision.Approve]: "Approved. Chase will send it shortly.",
  [Decision.Reject]: "Rejected. Chase will revise the draft.",
};

// What the user sees right after a decision lands. `decidedVia` is unknown for a moment after
// a conflict, until the event log catches up.
export const DECISION_NOTICES: Record<
  DecisionNoticeReason,
  (decision: Decision | undefined, decidedVia: InputSource | undefined) => string
> = {
  [DecisionNoticeReason.Yours]: (decision) => (decision ? DECISION_RESULTS[decision] : ""),
  [DecisionNoticeReason.Conflict]: (decision, decidedVia) =>
    decision && decidedVia
      ? `Already ${DECISION_LABELS[decision].toLowerCase()} ${INPUT_SOURCE_LABELS[decidedVia]}. Your decision wasn't applied.`
      : "Someone already decided this draft. Your decision wasn't applied.",
  [DecisionNoticeReason.Elsewhere]: (decision, decidedVia) =>
    decision && decidedVia ? `${DECISION_LABELS[decision]} ${INPUT_SOURCE_LABELS[decidedVia]}.` : "",
};

export const DECIDE_ERROR_MESSAGE = "Couldn't reach Chase, so nothing was decided. Try again.";

export const CONNECTION_STATUS_LABELS: Record<ConnectionStatus, string> = {
  [ConnectionStatus.Connecting]: "Connecting",
  [ConnectionStatus.Live]: "Live",
  [ConnectionStatus.Reconnecting]: "Reconnecting",
  [ConnectionStatus.Offline]: "Can't reach Chase",
};

export const AGENT_WORK_LABELS: Record<AgentWorkState, string> = {
  [AgentWorkState.InProgress]: "Working",
  [AgentWorkState.Done]: "Worked through",
  [AgentWorkState.Failed]: "Stopped with an error",
};

export const TOOL_STEP_LABELS: Record<AgentTool, string> = {
  [AgentTool.SendEmail]: "Drafted an email",
  [AgentTool.ScheduleFollowUp]: "Scheduled a follow-up",
  [AgentTool.UpdateCaseStatus]: "Updated the case status",
  [AgentTool.GetCaseOverview]: "Reviewed the case",
  [AgentTool.WriteTodos]: "Planned next steps",
  [AgentTool.ListFiles]: "Looked through its notes",
  [AgentTool.ReadFile]: "Read",
  [AgentTool.WriteFile]: "Wrote",
  [AgentTool.EditFile]: "Updated",
  [AgentTool.Glob]: "Searched its notes",
  [AgentTool.Grep]: "Searched its notes for",
  [AgentTool.Task]: "Asked a specialist",
};

export const PLAYBOOK_STEP_LABEL = "Checked the dispute playbook";

export const TIMELINE_LABELS: Record<TimelineEntryKind, string> = {
  [TimelineEntryKind.CaseOpened]: "Case opened",
  [TimelineEntryKind.UserMessage]: "You",
  [TimelineEntryKind.EmailReceived]: "Email from",
  [TimelineEntryKind.FollowUpDue]: "Time to follow up",
  [TimelineEntryKind.AgentWork]: "Worked on the case",
  [TimelineEntryKind.AgentMessage]: "Chase",
  [TimelineEntryKind.DraftReady]: "Drafted an email to",
  [TimelineEntryKind.Decision]: "Decided",
  [TimelineEntryKind.EmailSent]: "Sent",
  [TimelineEntryKind.EmailFailed]: "Couldn't send",
  [TimelineEntryKind.FollowUpScheduled]: "Will follow up",
  [TimelineEntryKind.StatusChanged]: "Marked the case",
  [TimelineEntryKind.Problem]: "Something went wrong",
};

// Failures that reach the timeline outside an agent run.
export const PROBLEM_LABELS: Record<typeof EventKind.RunFailed | typeof EventKind.InputDeadLettered, string> = {
  [EventKind.RunFailed]: "A run stopped with an error. Chase will try again.",
  [EventKind.InputDeadLettered]: "Chase gave up on an input after repeated failures.",
};
