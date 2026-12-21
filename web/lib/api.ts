// Thin client for the Chase API. The browser talks to it directly (CORS), including the SSE stream.

import {
  ApprovalStatus,
  CaseStatus,
  Decision,
  EventKind,
  InputKind,
  InputSource,
  type AgentTool,
} from "./constants";
import { API_URL } from "./config";

export type ChaseCase = {
  id: string;
  title: string;
  agent_type: string;
  status: CaseStatus;
  summary: string;
  created_at: string;
  updated_at: string;
};

export type ActionRequest = {
  name: AgentTool | string;
  args: Record<string, unknown>;
  description?: string;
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
  [EventKind.CaseCreated]: { title: string; agent_type?: string };
  [EventKind.CaseStatusChanged]: { status: CaseStatus; summary: string };
  [EventKind.InputReceived]: {
    inbox_id: number;
    kind: InputKind;
    source: InputSource;
    // message
    text?: string;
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
  [EventKind.AgentMessage]: { text: string };
  [EventKind.ToolCalled]: { name: string; args: Record<string, unknown>; tool_call_id: string };
  [EventKind.ToolResult]: { name: string; tool_call_id: string; content: string };
  [EventKind.ApprovalRequested]: { approval_id: string; action_requests: ActionRequest[] };
  [EventKind.ApprovalDecided]: { approval_id: string; decision: Decision; via: InputSource };
  [EventKind.EmailQueued]: { outbox_id: number; to: string; subject: string };
  [EventKind.EmailSent]: { outbox_id: number; to: string; subject: string };
  [EventKind.EmailSendFailed]: { outbox_id: number; to?: string; subject?: string; error?: string };
  [EventKind.TimerScheduled]: { timer_id: number; kind: string; due_at: string; reason?: string };
};

// A discriminated union: switching on `event.kind` narrows `event.payload`.
export type ChaseEvent = {
  [Kind in EventKind]: { case_id: string; seq: number; kind: Kind; payload: EventPayloads[Kind]; created_at: string };
}[EventKind];

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!response.ok) throw new ApiError(response.status, await response.text());
  return response.json() as Promise<T>;
}

// The stream endpoint replays everything after `after`, then keeps streaming. When the browser
// reconnects on its own it sends Last-Event-ID, which the server prefers over `after`.
export function caseEventStreamUrl(caseId: string, afterSeq: number): string {
  return `${API_URL}/cases/${caseId}/events?after=${afterSeq}`;
}

// The same endpoint with follow=false returns the backlog and closes: a one-shot catch-up.
async function fetchEventsAfter(caseId: string, afterSeq: number): Promise<ChaseEvent[]> {
  const response = await fetch(`${API_URL}/cases/${caseId}/events?after=${afterSeq}&follow=false`);
  if (!response.ok) throw new ApiError(response.status, await response.text());
  return parseServerSentEvents(await response.text());
}

// Each SSE event is a block of `field: value` lines separated by a blank line. We only need
// `data`, which holds the whole event as JSON (the `id` and `event` fields repeat seq and kind).
function parseServerSentEvents(text: string): ChaseEvent[] {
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
    .map((data) => JSON.parse(data) as ChaseEvent);
}

export const api = {
  listCases: () => request<ChaseCase[]>("/cases"),
  getCase: (caseId: string) => request<ChaseCase>(`/cases/${caseId}`),
  createCase: (title: string, details: string) =>
    request<ChaseCase>("/cases", {
      method: "POST",
      body: JSON.stringify({ title, details, source: InputSource.Web }),
    }),
  sendMessage: (caseId: string, text: string) =>
    request<{ inbox_id: number }>(`/cases/${caseId}/inputs`, {
      method: "POST",
      body: JSON.stringify({ text, source: InputSource.Web }),
    }),
  decideApproval: (approvalId: string, decision: Decision, message?: string) =>
    request<Approval>(`/approvals/${approvalId}`, {
      method: "POST",
      body: JSON.stringify({ decision, message: message || null, source: InputSource.Web }),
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
