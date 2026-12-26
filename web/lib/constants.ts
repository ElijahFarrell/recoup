// Every status, kind and source the web app reads or shows, defined once.
//
// The wire values mirror the backend's StrEnums in src/recoup/constants.py: change them there
// and here together. Human labels live in one map per enum, so a relabel is a one-line change.
// Each enum is an `as const` object plus a union type of its values, under the same name.

type ValueOf<T> = T[keyof T];

// ---------------------------------------------------------------------------------------------
// Wire values (mirrors of the backend)
// ---------------------------------------------------------------------------------------------

export const EventKind = {
  CaseCreated: "case.created",
  CaseSorted: "case.sorted",
  CaseStatusChanged: "case.status_changed",
  CaseModeChanged: "case.mode_changed",
  InputReceived: "input.received",
  InputDeadLettered: "input.dead_lettered",
  RunStarted: "run.started",
  RunParked: "run.parked",
  RunFinished: "run.finished",
  RunFailed: "run.failed",
  RunPaused: "run.paused",
  AgentMessage: "agent.message",
  ToolCalled: "tool.called",
  ToolResult: "tool.result",
  ApprovalRequested: "approval.requested",
  ApprovalDecided: "approval.decided",
  ApprovalReplaced: "approval.replaced",
  StepSuggested: "step.suggested",
  StepFinished: "step.finished",
  StepReplaced: "step.replaced",
  ButtonPressed: "browser.button_pressed",
  EmailQueued: "email.queued",
  EmailSent: "email.sent",
  EmailSendFailed: "email.send_failed",
  TimerScheduled: "timer.scheduled",
} as const;
export type EventKind = ValueOf<typeof EventKind>;

// EventSource only delivers named events to listeners registered for that name.
export const ALL_EVENT_KINDS: EventKind[] = Object.values(EventKind);

// Sent over the stream but never stored in the event log, so it has no seq.
export const LiveEventKind = {
  AgentTyping: "agent.typing",
} as const;
export type LiveEventKind = ValueOf<typeof LiveEventKind>;

export const CaseStatus = {
  Open: "open",
  Waiting: "waiting",
  Won: "won",
  Lost: "lost",
  Closed: "closed",
  NeedsAttention: "needs_attention",
} as const;
export type CaseStatus = ValueOf<typeof CaseStatus>;

export const FINISHED_CASE_STATUSES: ReadonlySet<CaseStatus> = new Set([CaseStatus.Won, CaseStatus.Lost, CaseStatus.Closed]);

export const InputKind = {
  Message: "message",
  EmailReceived: "email_received",
  TimerFired: "timer_fired",
  ApprovalDecision: "approval_decision",
  StepFinished: "step_finished",
} as const;
export type InputKind = ValueOf<typeof InputKind>;

export const CaseType = {
  Unsorted: "unsorted",
  MedicalBill: "medical_bill",
  Subscription: "subscription",
  General: "general",
} as const;
export type CaseType = ValueOf<typeof CaseType>;

export const AgentMode = {
  Ask: "ask",
  Auto: "auto",
  FullAccess: "full_access",
} as const;
export type AgentMode = ValueOf<typeof AgentMode>;

// The parts of Settings. Each is the last piece of its address.
export const SettingsSection = {
  General: "general",
  Connectors: "connectors",
  Playbooks: "playbooks",
  Memory: "memory",
} as const;
export type SettingsSection = ValueOf<typeof SettingsSection>;

// Where a remembered fact came from.
export const FactSource = {
  Settings: "settings",
  SaidInCase: "said_in_case",
  Outside: "outside",
} as const;
export type FactSource = ValueOf<typeof FactSource>;

// Whether a fact can stop being true. If it can, Recoup asks again after a while.
export const FactKind = {
  CanChange: "can_change",
  StaysTheSame: "stays_the_same",
} as const;
export type FactKind = ValueOf<typeof FactKind>;

export const Theme = {
  System: "system",
  Light: "light",
  Dark: "dark",
} as const;
export type Theme = ValueOf<typeof Theme>;

export const MediaType = {
  Jpeg: "image/jpeg",
  Png: "image/png",
  Gif: "image/gif",
  Webp: "image/webp",
  Pdf: "application/pdf",
  Text: "text/plain",
} as const;
export type MediaType = ValueOf<typeof MediaType>;

export function isImage(mediaType: MediaType): boolean {
  return mediaType.startsWith("image/");
}

// Mirrors src/recoup/files.py, which has the final say.
export const MAX_FILE_BYTES = 4 * 1024 * 1024;
export const MAX_FILES_PER_MESSAGE = 10;

export const StepOutcome = {
  Done: "done",
  Stuck: "stuck",
} as const;
export type StepOutcome = ValueOf<typeof StepOutcome>;

// What a website's login form asks for. Login also covers one with the password on its next page.
export const LoginAsk = {
  Login: "login",
  Password: "password",
  Code: "code",
} as const;
export type LoginAsk = ValueOf<typeof LoginAsk>;

// Where the agent has a website from, when it's a place anyone can write to.
export const SiteSource = {
  Email: "email",
  Web: "web",
} as const;
export type SiteSource = ValueOf<typeof SiteSource>;

export const SignInStatus = {
  SignedIn: "signed_in",
  // A new card is on its way: for a code, or for another site.
  AskedAgain: "asked_again",
  Rejected: "rejected",
  NoForm: "no_form",
} as const;
export type SignInStatus = ValueOf<typeof SignInStatus>;

export const ConnectorName = {
  Gmail: "gmail",
  Outlook: "outlook",
  GoogleDrive: "googledrive",
  GoogleCalendar: "googlecalendar",
} as const;
export type ConnectorName = ValueOf<typeof ConnectorName>;

// What you think of a message from the agent.
export const Rating = {
  Up: "up",
  Down: "down",
} as const;
export type Rating = ValueOf<typeof Rating>;

export const RATING_LABELS: Record<Rating, { name: string; question: string }> = {
  [Rating.Up]: { name: "Good answer", question: "What did it get right? (optional)" },
  [Rating.Down]: { name: "Bad answer", question: "What went wrong? (optional)" },
};

export const MAX_FEEDBACK_NOTE_CHARS = 2_000;

// The page someone chose to connect an account on. They come back to it.
export const ConnectFrom = {
  Home: "home",
  Settings: "settings",
} as const;
export type ConnectFrom = ValueOf<typeof ConnectFrom>;

export const ConnectorCategory = {
  Email: "email",
  FilesAndCalendar: "files_and_calendar",
} as const;
export type ConnectorCategory = ValueOf<typeof ConnectorCategory>;

// What the connectors screen shows: everything, one category, or only what you've connected.
export const ConnectorFilter = { All: "all", ...ConnectorCategory, Connected: "connected" } as const;
export type ConnectorFilter = ValueOf<typeof ConnectorFilter>;

export const FindingDecision = {
  Open: "open",
  Dismiss: "dismiss",
} as const;
export type FindingDecision = ValueOf<typeof FindingDecision>;

export const InputSource = {
  Api: "api",
  Web: "web",
  Cli: "cli",
  Email: "email",
  Scheduler: "scheduler",
  Slack: "slack",
  Test: "test",
} as const;
export type InputSource = ValueOf<typeof InputSource>;

// What stopped a case that ran out of money to spend.
export const SpendingLimit = {
  PersonMonthly: "person_monthly",
  AppDaily: "app_daily",
} as const;
export type SpendingLimit = ValueOf<typeof SpendingLimit>;

// Why signing in didn't work. The API adds it to the address it sends you back to.
export const SignInProblem = {
  Failed: "failed",
} as const;
export type SignInProblem = ValueOf<typeof SignInProblem>;
export const SIGN_IN_PROBLEM_PARAM = "sign_in_problem";

export const ApprovalStatus = {
  Pending: "pending",
  Approved: "approved",
  Rejected: "rejected",
  Replaced: "replaced",
} as const;
export type ApprovalStatus = ValueOf<typeof ApprovalStatus>;

export const Decision = {
  Approve: "approve",
  Reject: "reject",
} as const;
export type Decision = ValueOf<typeof Decision>;

// Tool names the agent can call: Recoup's own (src/recoup/agent/*tools.py) and Deep Agents'
// built-ins. Anything else falls back to a humanized tool name.
export const AgentTool = {
  SendEmail: "send_email",
  AskUserToDo: "ask_user_to_do",
  AskToConnect: "ask_to_connect",
  SearchWeb: "search_web",
  OpenPage: "open_page",
  LookAtPage: "look_at_page",
  Click: "click",
  FillIn: "fill_in",
  PressFinalButton: "press_final_button",
  HandOverBrowser: "hand_over_browser",
  ScheduleFollowUp: "schedule_follow_up",
  UpdateCaseStatus: "update_case_status",
  RememberFact: "remember_fact",
  ConfirmFact: "confirm_fact",
  GetCaseOverview: "get_case_overview",
  SearchMailbox: "search_mailbox",
  ReadEmailThread: "read_email_thread",
  SearchOutlook: "search_outlook",
  ReadOutlookEmail: "read_outlook_email",
  SearchDrive: "search_drive",
  ReadDriveFile: "read_drive_file",
  ReadEmailAttachment: "read_email_attachment",
  ReadOutlookAttachment: "read_outlook_attachment",
  SearchCalendar: "search_calendar",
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
  AgentTool.AskUserToDo,
  AgentTool.AskToConnect,
  AgentTool.ScheduleFollowUp,
  AgentTool.UpdateCaseStatus,
  AgentTool.PressFinalButton,
  AgentTool.HandOverBrowser,
]);

// They change what Recoup remembers.
export const MEMORY_TOOLS: ReadonlySet<string> = new Set([AgentTool.RememberFact, AgentTool.ConfirmFact]);

export const BROWSER_TOOLS: ReadonlySet<string> = new Set([
  AgentTool.OpenPage,
  AgentTool.LookAtPage,
  AgentTool.Click,
  AgentTool.FillIn,
  AgentTool.PressFinalButton,
  AgentTool.HandOverBrowser,
]);

// Where the agent reads playbooks. Runs from before the rename used /skills/, and their events
// are still in the log.
export const PLAYBOOK_PATH_PREFIXES = ["/playbooks/", "/skills/"];

// ---------------------------------------------------------------------------------------------
// Web-only values
// ---------------------------------------------------------------------------------------------

// What the file picker offers. Photos the server can't take as they are get converted first.
export const ATTACHABLE_TYPES = "image/*,application/pdf,text/*,.csv,.md,.eml";

// What a case agent is doing, derived from the event log (lib/caseDigest.ts). Listed in the
// order the home list sorts them: what needs the user first, finished cases last.
export const AgentStatus = {
  WaitingOnYou: "waiting_on_you",
  NeedsAttention: "needs_attention",
  Working: "working",
  Paused: "paused",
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
  CaseSorted: "case_sorted",
  UserMessage: "user_message",
  EmailReceived: "email_received",
  FollowUpDue: "follow_up_due",
  AgentWork: "agent_work",
  AgentMessage: "agent_message",
  DraftReady: "draft_ready",
  DraftWithdrawn: "draft_withdrawn",
  StepSuggested: "step_suggested",
  StepFinished: "step_finished",
  ButtonPressed: "button_pressed",
  Decision: "decision",
  EmailSent: "email_sent",
  EmailFailed: "email_failed",
  FollowUpScheduled: "follow_up_scheduled",
  StatusChanged: "status_changed",
  ModeChanged: "mode_changed",
  Paused: "paused",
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
  theme: "recoup:theme",
  newCaseDraft: "recoup:draft:new-case",
  newCaseMode: "recoup:mode:new-case",
  playbookDraft: (caseType: CaseType) => `recoup:draft:playbook:${caseType}`,
  caseMessageDraft: (caseId: string) => `recoup:draft:${caseId}`,
};

// ---------------------------------------------------------------------------------------------
// Human labels
// ---------------------------------------------------------------------------------------------

export const AGENT_STATUS_LABELS: Record<AgentStatus, string> = {
  [AgentStatus.WaitingOnYou]: "Waiting on you",
  [AgentStatus.NeedsAttention]: "Needs attention",
  [AgentStatus.Working]: "Working",
  [AgentStatus.Paused]: "Paused",
  [AgentStatus.Queued]: "Queued",
  [AgentStatus.FollowUpScheduled]: "Follow-up scheduled",
  [AgentStatus.WaitingOnThem]: "Waiting on them",
  [AgentStatus.Idle]: "Idle",
  [AgentStatus.Won]: "Won",
  [AgentStatus.Closed]: "Closed",
};

// "What happens next" for statuses where that adds something to the status itself. A
// follow-up and a pause add their date after the label.
export const NEXT_STEP_LABELS: Partial<Record<AgentStatus, string>> = {
  [AgentStatus.WaitingOnYou]: "Needs you first",
  [AgentStatus.Paused]: "Continues",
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

export const CASE_TYPE_LABELS: Record<CaseType, string> = {
  [CaseType.Unsorted]: "not sorted yet",
  [CaseType.MedicalBill]: "a medical bill",
  [CaseType.Subscription]: "a subscription",
  [CaseType.General]: "a general refund",
};

export const AGENT_MODE_LABELS: Record<AgentMode, { name: string; description: string }> = {
  [AgentMode.Ask]: { name: "Ask", description: "Also asks before looking in your accounts or opening a website." },
  [AgentMode.Auto]: { name: "Auto", description: "Looks things up and uses websites by itself. Asks before every email and every final button." },
  [AgentMode.FullAccess]: { name: "Full access", description: "Emails go straight out, and buttons get pressed. It only asks before writing to an address it found on the web." },
};

export const SETTINGS_SECTION_LABELS: Record<SettingsSection, string> = {
  [SettingsSection.General]: "General",
  [SettingsSection.Connectors]: "Connectors",
  [SettingsSection.Playbooks]: "Playbooks",
  [SettingsSection.Memory]: "Memory",
};

export const FACT_KIND_LABELS: Record<FactKind, string> = {
  [FactKind.CanChange]: "Can change",
  [FactKind.StaysTheSame]: "Stays the same",
};

export const FACT_KIND_DESCRIPTIONS: Record<FactKind, string> = {
  [FactKind.CanChange]: "Like an insurer or an address. After 90 days, your agents check with you before using it.",
  [FactKind.StaysTheSame]: "Like how you sign your emails. Your agents won't ask about it again.",
};

export const THEME_LABELS: Record<Theme, string> = {
  [Theme.System]: "System",
  [Theme.Light]: "Light",
  [Theme.Dark]: "Dark",
};

// The API's MAX_PLAYBOOK_CHARS.
export const MAX_PLAYBOOK_CHARS = 20_000;

// The API's MAX_FACT_CHARS.
export const MAX_FACT_CHARS = 200;

export const STEP_OUTCOME_LABELS: Record<StepOutcome, string> = {
  [StepOutcome.Done]: "Done",
  [StepOutcome.Stuck]: "I got stuck",
};

export const SITE_SOURCE_WARNINGS: Record<SiteSource, string> = {
  [SiteSource.Email]: "Your agent has this site from an email. Check that it's the real one before you sign in.",
  [SiteSource.Web]: "Your agent found this site on the web. Check that it's the real one before you sign in.",
};

export const SIGN_IN_PROBLEMS: Partial<Record<SignInStatus | "failed", string>> = {
  [SignInStatus.Rejected]: "The site didn't accept that. Try again, or use the browser yourself to see why.",
  [SignInStatus.NoForm]: "The page isn't asking for this any more, so nothing was typed. Use the browser yourself to see it.",
  failed: "Couldn't reach the page. Try again, or use the browser yourself.",
};

// What the agent hears when you turn down a connect card.
export const DECLINED_TO_CONNECT = "I'd rather not connect it.";

export const CONNECTOR_LABELS: Record<ConnectorName, { name: string; use: string }> = {
  [ConnectorName.Gmail]: { name: "Gmail", use: "Finds bills and replies. Sends what you approve." },
  [ConnectorName.Outlook]: { name: "Outlook", use: "Finds bills, receipts and replies. Can't send yet." },
  [ConnectorName.GoogleDrive]: { name: "Google Drive", use: "Finds saved bills and contracts." },
  [ConnectorName.GoogleCalendar]: { name: "Google Calendar", use: "Checks when an appointment or booking was." },
};

// The email apps Recoup can send from.
export const SENDING_CONNECTORS: ReadonlySet<ConnectorName> = new Set([ConnectorName.Gmail]);

export const CONNECTOR_CATEGORIES: Record<ConnectorName, ConnectorCategory> = {
  [ConnectorName.Gmail]: ConnectorCategory.Email,
  [ConnectorName.Outlook]: ConnectorCategory.Email,
  [ConnectorName.GoogleDrive]: ConnectorCategory.FilesAndCalendar,
  [ConnectorName.GoogleCalendar]: ConnectorCategory.FilesAndCalendar,
};

export const CONNECTOR_CATEGORY_LABELS: Record<ConnectorCategory, string> = {
  [ConnectorCategory.Email]: "Email",
  [ConnectorCategory.FilesAndCalendar]: "Files and calendar",
};

export const INPUT_SOURCE_LABELS: Record<InputSource, string> = {
  [InputSource.Api]: "via the API",
  [InputSource.Web]: "from the web",
  [InputSource.Cli]: "from the terminal",
  [InputSource.Email]: "by email",
  [InputSource.Scheduler]: "on schedule",
  [InputSource.Slack]: "from Slack",
  [InputSource.Test]: "from a test",
};

export const DECISION_LABELS: Record<Decision, string> = {
  [Decision.Approve]: "Approved",
  [Decision.Reject]: "Rejected",
};

export const DECISION_ACTION_LABELS: Record<Decision, string> = {
  [Decision.Approve]: "Approve",
  [Decision.Reject]: "Reject",
};

export const DECISION_PENDING_LABELS: Record<Decision, string> = {
  [Decision.Approve]: "Approving…",
  [Decision.Reject]: "Rejecting…",
};

const DECISION_RESULTS: Record<Decision, string> = {
  [Decision.Approve]: "Approved. Recoup is on it.",
  [Decision.Reject]: "Rejected. Recoup will take another look.",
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
      : "Someone already decided this. Your decision wasn't applied.",
  [DecisionNoticeReason.Elsewhere]: (decision, decidedVia) =>
    decision && decidedVia ? `${DECISION_LABELS[decision]} ${INPUT_SOURCE_LABELS[decidedVia]}.` : "",
};

export const DECIDE_ERROR_MESSAGE = "Couldn't reach Recoup, so nothing was decided. Try again.";

export const CONNECTION_STATUS_LABELS: Record<ConnectionStatus, string> = {
  [ConnectionStatus.Connecting]: "Connecting",
  [ConnectionStatus.Live]: "Live",
  [ConnectionStatus.Reconnecting]: "Reconnecting",
  [ConnectionStatus.Offline]: "Can't reach Recoup",
};

export const AGENT_WORK_LABELS: Record<AgentWorkState, string> = {
  [AgentWorkState.InProgress]: "Working",
  [AgentWorkState.Done]: "Worked through",
  [AgentWorkState.Failed]: "Stopped with an error",
};

export const TOOL_STEP_LABELS: Record<AgentTool, string> = {
  [AgentTool.SendEmail]: "Drafted an email",
  [AgentTool.AskUserToDo]: "Gave you a step",
  [AgentTool.AskToConnect]: "Asked to connect an account",
  [AgentTool.SearchWeb]: "Searched the web for",
  [AgentTool.OpenPage]: "Opened",
  [AgentTool.LookAtPage]: "Read the page",
  [AgentTool.Click]: "Clicked on the page",
  [AgentTool.FillIn]: "Filled in the page",
  [AgentTool.PressFinalButton]: "Wants to press",
  [AgentTool.HandOverBrowser]: "Handed you the browser",
  [AgentTool.ScheduleFollowUp]: "Scheduled a follow-up",
  [AgentTool.UpdateCaseStatus]: "Updated the case status",
  [AgentTool.RememberFact]: "Noted for your other cases:",
  [AgentTool.ConfirmFact]: "Checked that something it remembers is still true",
  [AgentTool.GetCaseOverview]: "Reviewed the case",
  [AgentTool.SearchMailbox]: "Searched your Gmail for",
  [AgentTool.ReadEmailThread]: "Read an email thread in your Gmail",
  [AgentTool.SearchOutlook]: "Searched your Outlook for",
  [AgentTool.ReadOutlookEmail]: "Read an email in your Outlook",
  [AgentTool.SearchDrive]: "Searched your Drive for",
  [AgentTool.ReadDriveFile]: "Opened a file in your Drive",
  [AgentTool.ReadEmailAttachment]: "Opened",
  [AgentTool.ReadOutlookAttachment]: "Opened",
  [AgentTool.SearchCalendar]: "Searched your calendar for",
  [AgentTool.WriteTodos]: "Planned next steps",
  [AgentTool.ListFiles]: "Looked through its notes",
  [AgentTool.ReadFile]: "Read",
  [AgentTool.WriteFile]: "Wrote",
  [AgentTool.EditFile]: "Updated",
  [AgentTool.Glob]: "Searched its notes",
  [AgentTool.Grep]: "Searched its notes for",
  [AgentTool.Task]: "Asked a specialist",
};

export const PLAYBOOK_STEP_LABEL = "Checked a playbook";

export const TIMELINE_LABELS: Record<TimelineEntryKind, string> = {
  [TimelineEntryKind.CaseOpened]: "Case opened",
  [TimelineEntryKind.CaseSorted]: "Handling it as",
  [TimelineEntryKind.UserMessage]: "You",
  [TimelineEntryKind.EmailReceived]: "Email from",
  [TimelineEntryKind.FollowUpDue]: "Time to follow up",
  [TimelineEntryKind.AgentWork]: "Worked on the case",
  [TimelineEntryKind.AgentMessage]: "Recoup",
  [TimelineEntryKind.DraftReady]: "Drafted an email to",
  [TimelineEntryKind.DraftWithdrawn]: "Dropped that request, because something new came in",
  [TimelineEntryKind.StepSuggested]: "Gave you a step",
  [TimelineEntryKind.StepFinished]: "You answered the step",
  [TimelineEntryKind.ButtonPressed]: "Pressed",
  [TimelineEntryKind.Decision]: "Decided",
  [TimelineEntryKind.EmailSent]: "Sent",
  [TimelineEntryKind.EmailFailed]: "Couldn't send",
  [TimelineEntryKind.FollowUpScheduled]: "Will follow up",
  [TimelineEntryKind.StatusChanged]: "Marked the case",
  [TimelineEntryKind.ModeChanged]: "You switched to",
  [TimelineEntryKind.Paused]: "Paused",
  [TimelineEntryKind.Problem]: "Something went wrong",
};

export const LOOKUP_REQUEST_LABEL = "Asked to look in your accounts";

// Failures that reach the timeline outside an agent run.
export const PROBLEM_LABELS: Record<typeof EventKind.RunFailed | typeof EventKind.InputDeadLettered, string> = {
  [EventKind.RunFailed]: "A run stopped with an error. Recoup will try again.",
  [EventKind.InputDeadLettered]: "Recoup gave up on an input after repeated failures.",
};

export const PAUSED_LABELS: Record<SpendingLimit, string> = {
  [SpendingLimit.PersonMonthly]: "Paused: you've used this month's free allowance. This continues by itself when it renews.",
  [SpendingLimit.AppDaily]: "Paused: Recoup has reached its limit for today. This continues by itself tomorrow.",
};

// What Kernel's live view tells the page it's embedded in.
export const LiveViewMessage = {
  Playing: "KERNEL_PLAYING",
  ConnectionFailed: "KERNEL_CONNECTION_FAILED",
} as const;

export const SIGN_IN_PROBLEM_LABELS: Record<SignInProblem, string> = {
  [SignInProblem.Failed]: "Signing in didn't finish. Try again.",
};
