// Thin client for the Recoup API. It's on the same site, so the login cookie goes with every request,
// the SSE stream and file links included.

import {
  type AgentMode,
  ApprovalStatus,
  CaseStatus,
  type CaseType,
  ConnectFrom,
  type ConnectorName,
  type Rating,
  Decision,
  EventKind,
  type FindingDecision,
  InputKind,
  InputSource,
  SpendingLimit,
  type LiveEventKind,
  type MediaType,
  type LoginAsk,
  type SignInStatus,
  type SiteSource,
  type StepOutcome,
  type AgentTool,
  type FactSource,
} from "./constants";
import { API_URL } from "./config";

export type RecoupCase = {
  id: string;
  title: string;
  agent_type: CaseType;
  status: CaseStatus;
  summary: string;
  // In dollars. Null until the agent knows it.
  amount_at_stake: number | null;
  mode: AgentMode;
  created_at: string;
  updated_at: string;
};

export type AttachedFile = { id: string; name: string; media_type: MediaType; size_bytes: number };

export type ActionRequest = {
  name: AgentTool | string;
  args: Record<string, unknown>;
  description?: string;
};

// `can_sign_out` is false when the server has no login: everything belongs to one local user.
// `reads_reports`: this is who runs Recoup.
export type Account = { name: string; email: string; can_sign_out: boolean; reads_reports: boolean };

// `share_case` leaves a copy of the case, up to that message, with whoever runs Recoup.
export type FeedbackFields = { rating: Rating; note: string; share_case: boolean };
export type Feedback = FeedbackFields & { event_seq: number };

// Someone's feedback, as whoever runs Recoup sees it.
export type Report = {
  id: string;
  rating: Rating;
  note: string;
  person: string;
  case_type: CaseType;
  // The names of the tools the agent had used just before.
  tools: string[];
  is_shared: boolean;
  updated_at: string;
};
// `events` is null unless the case was shared.
export type ReportWithCase = Report & { events: RecoupEvent[] | null };

// `used_percent` is null for someone without a limit.
export type Allowance = { used_percent: number | null; renews_at: string };

// `addresses`: the accounts connected, for email. The first is the default.
export type Connector = { name: ConnectorName; connected: boolean; addresses: string[] };

export type EmailAccount = { name: ConnectorName; address: string };

// How the agent handles one kind of case. `instructions` is the Markdown the agent reads.
export type Playbook = {
  case_type: CaseType;
  title: string;
  description: string;
  instructions: string;
  // You rewrote it, so it no longer follows ours.
  is_edited: boolean;
  // Ours has changed since you did.
  has_newer_default: boolean;
};

// Something Recoup remembers about you. `confirmed_at` is null while it waits for your yes, and
// `ended_at` is set once another fact took its place.
export type Fact = {
  id: string;
  text: string;
  can_change: boolean;
  source: FactSource;
  case_id: string | null;
  // Your own words, when you said it in a case.
  quote: string | null;
  replaces_id: string | null;
  needs_confirming: boolean;
  confirmed_at: string | null;
  ended_at: string | null;
  created_at: string;
};

export type FactFields = { text: string; can_change: boolean };

// Which words of a draft come from a remembered fact, lowercased.
export type WordsFromMemory = { fact_id: string; words: string[] };

// `available` is false when the server has no Composio key: nothing can be connected, and
// approved emails are only recorded.
export type Connectors = { available: boolean; connectors: Connector[] };

// `available` is false when the server has no Kernel key. `has_logins`: the agent has used the
// browser before, so sites may still be signed in.
export type AgentBrowser = { available: boolean; has_logins: boolean };

// `available` is false when the server has no Slack app.
export type SlackStatus = { available: boolean; connected: boolean };

// A charge the email scan wants to ask about.
export type Finding = {
  id: string;
  merchant: string;
  title: string;
  reason: string;
  case_type: CaseType;
  case_id: string | null;
  received_at: string;
};

type Approval = {
  id: string;
  case_id: string;
  status: ApprovalStatus;
  action_requests: ActionRequest[];
  decision: Record<string, unknown> | null;
  decided_via: InputSource | null;
  created_at: string;
};

// The payload of each event kind, as written by the backend (runner.py, approvals.py, inbox.py,
// outbox.py, timers.py, worker.py, agent/tools.py).
type EventPayloads = {
  [EventKind.CaseCreated]: { title: string; agent_type?: CaseType };
  [EventKind.CaseSorted]: { title: string; agent_type: CaseType; other_cases: { id: string; title: string }[] };
  // The last two are missing on events from before the details panel.
  [EventKind.CaseStatusChanged]: { status: CaseStatus; summary: string; needed_from_user?: string; amount_at_stake?: number | null };
  [EventKind.CaseModeChanged]: { mode: AgentMode; source: InputSource };
  [EventKind.InputReceived]: {
    inbox_id: number;
    kind: InputKind;
    source: InputSource;
    // message
    text?: string;
    files?: AttachedFile[];
    // email_received
    from_address?: string;
    subject?: string;
    body?: string;
    // timer_fired
    timer_id?: number;
    reason?: string;
    // approval_decision
    approval_id?: string;
    decisions?: { type: Decision; message?: string }[];
  };
  [EventKind.InputDeadLettered]: { inbox_id: number; error?: string };
  [EventKind.RunStarted]: { inbox_id: number; input_kind: InputKind; worker: string };
  [EventKind.RunParked]: { inbox_id: number };
  [EventKind.RunFinished]: { inbox_id: number };
  [EventKind.RunFailed]: { inbox_id: number; error: string };
  [EventKind.RunPaused]: { inbox_id: number; limit: SpendingLimit; renews_at: string };
  [EventKind.AgentMessage]: { text: string };
  [EventKind.ToolCalled]: { name: string; args: Record<string, unknown>; tool_call_id: string };
  [EventKind.ToolResult]: { name: string; tool_call_id: string; content: string };
  // The optional ones are missing on older drafts.
  [EventKind.ApprovalRequested]: {
    approval_id: string;
    action_requests: ActionRequest[];
    from_memory?: WordsFromMemory[];
    address_from_web?: boolean;
    // Set when it goes out as a reply, under that conversation's subject.
    reply_subject?: string | null;
    // The account it goes out from, and the ones you could pick instead. A reply stays in its own account.
    from_address?: string | null;
    from_options?: string[];
  };
  [EventKind.ApprovalDecided]: { approval_id: string; decision: Decision; via: InputSource; from_address?: string | null };
  [EventKind.ApprovalReplaced]: { approval_id: string };
  [EventKind.StepSuggested]: {
    step_id: string;
    title: string;
    instructions: string;
    url: string;
    text_to_paste: string;
    // Set when the step is to connect this account.
    connector?: ConnectorName;
    // Set when the step happens on the page open in the agent's browser.
    in_browser?: boolean;
    // Set when that page is a login form. The site is the browser's real address.
    sign_in?: { site: string; asks_for: LoginAsk; site_from: SiteSource | null };
  };
  [EventKind.StepFinished]: { step_id: string; outcome: StepOutcome; note: string | null };
  [EventKind.StepReplaced]: { step_id: string };
  [EventKind.ButtonPressed]: { button: string; site: string; what_happens: string };
  [EventKind.EmailQueued]: { outbox_id: number; to: string; subject: string };
  [EventKind.EmailSent]: { outbox_id: number; to: string; subject: string };
  [EventKind.EmailSendFailed]: { outbox_id: number; to?: string; subject?: string; error?: string };
  [EventKind.TimerScheduled]: { timer_id: number; kind: string; due_at: string; reason?: string };
};

// A discriminated union: switching on `event.kind` narrows `event.payload`.
export type RecoupEvent = {
  [Kind in EventKind]: { case_id: string; seq: number; kind: Kind; payload: EventPayloads[Kind]; created_at: string };
}[EventKind];

// The reply being written right now: its whole text so far, or "" when nothing is.
export type AgentTypingEvent = {
  case_id: string;
  kind: typeof LiveEventKind.AgentTyping;
  payload: { message_id: string | null; text: string };
};

export type SignInFields = { username?: string; password?: string; code?: string };

const SIGNED_OUT = 401;
const NOT_FOUND = 404;

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }

  get isNotFound(): boolean {
    return this.status === NOT_FOUND;
  }

  get isSignedOut(): boolean {
    return this.status === SIGNED_OUT;
  }

  // The API's own explanation, when it gave one.
  get detail(): string | undefined {
    try {
      const detail: unknown = JSON.parse(this.message).detail;
      return typeof detail === "string" ? detail : undefined;
    } catch {
      return undefined; // not from our API, for example a proxy's error page
    }
  }
}

const NO_CONTENT = 204;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!response.ok) throw new ApiError(response.status, await response.text());
  return (response.status === NO_CONTENT ? undefined : await response.json()) as T;
}

// The stream endpoint replays everything after `after`, then keeps streaming. When the browser
// reconnects on its own it sends Last-Event-ID, which the server prefers over `after`.
export function caseEventStreamUrl(caseId: string, afterSeq: number): string {
  return `${API_URL}/cases/${caseId}/events?after=${afterSeq}`;
}

// A page to open, not a request: it leads to WorkOS and back to `returnTo`.
export function signInUrl(returnTo: string): string {
  return `${API_URL}/auth/login?${new URLSearchParams({ return_to: returnTo })}`;
}

export function fileUrl(fileId: string): string {
  return `${API_URL}/files/${fileId}`;
}

// The same endpoint with follow=false returns the backlog and closes: a one-shot catch-up.
async function fetchEventsAfter(caseId: string, afterSeq: number): Promise<RecoupEvent[]> {
  const response = await fetch(`${API_URL}/cases/${caseId}/events?after=${afterSeq}&follow=false`);
  if (!response.ok) throw new ApiError(response.status, await response.text());
  return parseServerSentEvents(await response.text());
}

// Each SSE event is a block of `field: value` lines separated by a blank line. We only need
// `data`, which holds the whole event as JSON (the `id` and `event` fields repeat seq and kind).
function parseServerSentEvents(text: string): RecoupEvent[] {
  return text
    .split(/\r?\n\r?\n/)
    .map((block) =>
      block
        .split(/\r?\n/)
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice("data:".length).trimStart())
        .join("\n"),
    )
    .filter((data) => data.length > 0)
    .map((data) => JSON.parse(data) as RecoupEvent);
}

export const api = {
  getAllowance: () => request<Allowance>("/allowance"),
  listCases: () => request<RecoupCase[]>("/cases"),
  getCase: (caseId: string) => request<RecoupCase>(`/cases/${caseId}`),
  deleteCase: (caseId: string) => request<void>(`/cases/${caseId}`, { method: "DELETE" }),
  createCase: ({ title, details, fileIds, mode }: { title: string; details: string; fileIds: string[]; mode: AgentMode }) =>
    request<RecoupCase>("/cases", {
      method: "POST",
      body: JSON.stringify({ title, details, file_ids: fileIds, mode, source: InputSource.Web }),
    }),
  sendMessage: (caseId: string, text: string, fileIds: string[]) =>
    request<{ inbox_id: number | null }>(`/cases/${caseId}/inputs`, {
      method: "POST",
      body: JSON.stringify({ text, file_ids: fileIds, source: InputSource.Web }),
    }),
  setMode: (caseId: string, mode: AgentMode) =>
    request<RecoupCase>(`/cases/${caseId}/mode`, { method: "PUT", body: JSON.stringify({ mode, source: InputSource.Web }) }),
  uploadFile: (name: string, content: Blob) =>
    request<AttachedFile>(`/files?name=${encodeURIComponent(name)}`, {
      method: "POST",
      body: content,
      headers: { "Content-Type": "application/octet-stream" },
    }),
  discardFile: (fileId: string) => request<void>(`/files/${fileId}`, { method: "DELETE" }),
  decideApproval: ({ approvalId, decision, note, fromAddress }: { approvalId: string; decision: Decision; note?: string; fromAddress?: string }) =>
    request<Approval>(`/approvals/${approvalId}`, {
      method: "POST",
      body: JSON.stringify({ decision, message: note || null, from_address: fromAddress ?? null, source: InputSource.Web }),
    }),
  finishStep: (caseId: string, stepId: string, outcome: StepOutcome, note?: string) =>
    request<{ step_id: string }>(`/cases/${caseId}/steps/${stepId}`, {
      method: "POST",
      body: JSON.stringify({ outcome, note: note || null, source: InputSource.Web }),
    }),
  signIn: (caseId: string, stepId: string, fields: SignInFields) =>
    request<{ status: SignInStatus }>(`/cases/${caseId}/steps/${stepId}/sign-in`, {
      method: "POST",
      body: JSON.stringify({ ...fields, source: InputSource.Web }),
    }),
  listFeedback: (caseId: string) => request<Feedback[]>(`/cases/${caseId}/feedback`),
  giveFeedback: (caseId: string, eventSeq: number, fields: FeedbackFields) =>
    request<Feedback>(`/cases/${caseId}/feedback/${eventSeq}`, { method: "PUT", body: JSON.stringify(fields) }),
  takeBackFeedback: (caseId: string, eventSeq: number) => request<void>(`/cases/${caseId}/feedback/${eventSeq}`, { method: "DELETE" }),
  listReports: () => request<Report[]>("/reports"),
  getReport: (reportId: string) => request<ReportWithCase>(`/reports/${reportId}`),
  getAccount: () => request<Account>("/me"),
  signOut: () => request<{ url: string }>("/auth/logout", { method: "POST" }),
  // Answers with where to go next, like signing out does.
  deleteAccount: () => request<{ url: string }>("/me", { method: "DELETE" }),
  getSlack: () => request<SlackStatus>("/slack"),
  connectSlack: () => request<{ sign_in_url: string }>("/slack/connect", { method: "POST" }),
  disconnectSlack: () => request<void>("/slack", { method: "DELETE" }),
  getBrowser: () => request<AgentBrowser>("/browser"),
  // Where to watch and use the case's browser. With a step, a browser that closed opens again on its page.
  viewBrowser: ({ caseId, stepId }: { caseId: string; stepId?: string }) =>
    request<{ live_view_url: string }>(`/cases/${caseId}/browser/view${stepId ? `?step_id=${stepId}` : ""}`, { method: "POST" }),
  forgetBrowserLogins: () => request<void>("/browser/logins", { method: "DELETE" }),
  listConnectors: () => request<Connectors>("/connectors"),
  // Signing in comes back to the case, if there is one, or else to the page it started from.
  connect: ({ name, caseId, connectFrom = ConnectFrom.Settings }: { name: ConnectorName; caseId?: string; connectFrom?: ConnectFrom }) =>
    request<{ sign_in_url: string }>(`/connectors/${name}/connect?${caseId ? `case_id=${caseId}` : `connect_from=${connectFrom}`}`, { method: "POST" }),
  // Without an address: every account of that app.
  disconnect: ({ name, address }: { name: ConnectorName; address?: string }) =>
    request<void>(`/connectors/${name}${address ? `?address=${encodeURIComponent(address)}` : ""}`, { method: "DELETE" }),
  setDefaultAccount: ({ name, address }: EmailAccount) =>
    request<void>(`/connectors/${name}/default`, { method: "PUT", body: JSON.stringify({ address }) }),
  listPlaybooks: () => request<Playbook[]>("/playbooks"),
  savePlaybook: (caseType: CaseType, instructions: string) =>
    request<Playbook>(`/playbooks/${caseType}`, { method: "PUT", body: JSON.stringify({ instructions }) }),
  resetPlaybook: (caseType: CaseType) => request<Playbook>(`/playbooks/${caseType}`, { method: "DELETE" }),
  listFacts: () => request<Fact[]>("/memory"),
  addFact: (fact: FactFields) => request<Fact>("/memory", { method: "POST", body: JSON.stringify(fact) }),
  editFact: (factId: string, fact: FactFields) => request<Fact>(`/memory/${factId}`, { method: "PUT", body: JSON.stringify(fact) }),
  confirmFact: (factId: string) => request<Fact>(`/memory/${factId}/confirm`, { method: "POST" }),
  forgetFact: (factId: string) => request<void>(`/memory/${factId}`, { method: "DELETE" }),
  // Looks for answers to the emails Recoup sent. New ones show up in their case.
  checkReplies: () => request<{ new_replies: number }>("/replies/check", { method: "POST" }),
  listFindings: () => request<Finding[]>("/findings"),
  scanEmail: () => request<{ new_findings: number }>("/findings/scan", { method: "POST" }),
  decideFinding: (findingId: string, decision: FindingDecision) =>
    request<Finding>(`/findings/${findingId}`, {
      method: "POST",
      body: JSON.stringify({ decision, source: InputSource.Web }),
    }),
  simulateInboundEmail: (caseId: string, email: { fromAddress: string; subject: string; body: string }) =>
    request<{ inbox_id: number }>("/webhooks/email", {
      method: "POST",
      body: JSON.stringify({
        case_id: caseId,
        from_address: email.fromAddress,
        subject: email.subject,
        body: email.body,
      }),
    }),
  fetchEventsAfter,
};
