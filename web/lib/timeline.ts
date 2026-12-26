// Turns a case's raw event log into a readable timeline.
//
// What people said (you, Recoup, the other side) and what happened (a draft, a decision, a send,
// a follow-up) each get an entry. Bookkeeping events (run.*, tool.result, email.queued) don't.
// The agent's tool calls inside one run collapse into a single "worked through N steps" entry,
// written as plain sentences.

import type { ActionRequest, AttachedFile, RecoupEvent, WordsFromMemory } from "./api";
import {
  AGENT_MODE_LABELS,
  AGENT_WORK_LABELS,
  type AgentMode,
  AgentTool,
  AgentWorkState,
  CaseStatus,
  CASE_STATUS_LABELS,
  CaseType,
  CASE_TYPE_LABELS,
  Decision,
  DECISION_LABELS,
  EventKind,
  InputKind,
  InputSource,
  INPUT_SOURCE_LABELS,
  LOOKUP_REQUEST_LABEL,
  PLAYBOOK_STEP_LABEL,
  PAUSED_LABELS,
  PROBLEM_LABELS,
  type SpendingLimit,
  PLAYBOOK_PATH_PREFIXES,
  StepOutcome,
  STEP_OUTCOME_LABELS,
  TIMELINE_LABELS,
  TimelineEntryKind,
  TOOL_STEP_LABELS,
  TOOLS_WITH_OWN_ENTRY,
} from "./constants";

type AgentStep = { id: string; sentence: string; detail?: string };

type Entry<Kind extends TimelineEntryKind, Fields> = { kind: Kind; id: string; at: string } & Fields;

export type AgentWorkEntry = Entry<
  typeof TimelineEntryKind.AgentWork,
  { state: AgentWorkState; steps: AgentStep[]; error?: string }
>;

type DraftEntry = Entry<
  typeof TimelineEntryKind.DraftReady,
  { approvalId: string; actionRequests: ActionRequest[]; fromMemory: WordsFromMemory[]; isAddressFromWeb: boolean; replySubject: string | null; fromAddress: string | null; isPending: boolean }
>;

type DecisionEntry = Entry<
  typeof TimelineEntryKind.Decision,
  { decision: Decision; via: InputSource; note?: string }
>;

export type TimelineEntry =
  | Entry<typeof TimelineEntryKind.CaseOpened, { title: string }>
  | Entry<typeof TimelineEntryKind.CaseSorted, { caseType: CaseType; otherCases: { id: string; title: string }[] }>
  | Entry<typeof TimelineEntryKind.UserMessage, { text: string; files: AttachedFile[]; source: InputSource }>
  | Entry<typeof TimelineEntryKind.EmailReceived, { fromAddress: string; subject: string; body: string }>
  | Entry<typeof TimelineEntryKind.FollowUpDue, { reason: string }>
  | AgentWorkEntry
  | Entry<typeof TimelineEntryKind.AgentMessage, { text: string; seq: number }>
  | DraftEntry
  | DecisionEntry
  | Entry<typeof TimelineEntryKind.DraftWithdrawn, object>
  | Entry<typeof TimelineEntryKind.StepSuggested, { title: string; instructions: string; textToPaste: string }>
  | Entry<typeof TimelineEntryKind.StepFinished, { outcome: StepOutcome; note: string | null }>
  | Entry<typeof TimelineEntryKind.ButtonPressed, { button: string; site: string; whatHappens: string }>
  | Entry<typeof TimelineEntryKind.EmailSent, { to: string; subject: string }>
  | Entry<typeof TimelineEntryKind.EmailFailed, { to: string; subject: string; error?: string }>
  | Entry<typeof TimelineEntryKind.FollowUpScheduled, { dueAt: string; reason: string }>
  | Entry<typeof TimelineEntryKind.StatusChanged, { status: CaseStatus; summary: string }>
  | Entry<typeof TimelineEntryKind.ModeChanged, { mode: AgentMode }>
  | Entry<typeof TimelineEntryKind.Paused, { limit: SpendingLimit }>
  | Entry<typeof TimelineEntryKind.Problem, { text: string; detail?: string }>;

export function buildTimeline(events: RecoupEvent[]): TimelineEntry[] {
  const entries: TimelineEntry[] = [];
  const draftsByApprovalId = new Map<string, DraftEntry>();
  const decisionsByApprovalId = new Map<string, DecisionEntry>();
  let currentWork: AgentWorkEntry | null = null;

  const startWork = (event: RecoupEvent): AgentWorkEntry => {
    const work: AgentWorkEntry = {
      kind: TimelineEntryKind.AgentWork,
      id: `work-${event.seq}`,
      at: event.created_at,
      state: AgentWorkState.InProgress,
      steps: [],
    };
    entries.push(work);
    return work;
  };

  for (const event of events) {
    const id = `${event.kind}-${event.seq}`;
    const at = event.created_at;
    switch (event.kind) {
      case EventKind.CaseCreated:
        entries.push({ kind: TimelineEntryKind.CaseOpened, id, at, title: event.payload.title });
        break;

      case EventKind.CaseSorted:
        entries.push({ kind: TimelineEntryKind.CaseSorted, id, at, caseType: event.payload.agent_type, otherCases: event.payload.other_cases });
        break;

      case EventKind.InputReceived: {
        const input = event.payload;
        if (input.kind === InputKind.Message) {
          entries.push({ kind: TimelineEntryKind.UserMessage, id, at, text: input.text ?? "", files: input.files ?? [], source: input.source });
        } else if (input.kind === InputKind.EmailReceived) {
          entries.push({
            kind: TimelineEntryKind.EmailReceived,
            id,
            at,
            fromAddress: input.from_address ?? "",
            subject: input.subject ?? "",
            body: input.body ?? "",
          });
        } else if (input.kind === InputKind.TimerFired) {
          entries.push({ kind: TimelineEntryKind.FollowUpDue, id, at, reason: input.reason ?? "" });
        } else if (input.kind === InputKind.ApprovalDecision && input.approval_id) {
          // A rejection's note travels with the resume input, right after approval.decided.
          const decision = decisionsByApprovalId.get(input.approval_id);
          const note = input.decisions?.find((hitlDecision) => hitlDecision.message)?.message;
          if (decision && decision.decision === Decision.Reject && note) decision.note = note;
        }
        break;
      }

      case EventKind.RunStarted:
        currentWork = startWork(event);
        break;

      case EventKind.RunFinished:
      case EventKind.RunParked:
        if (currentWork) currentWork.state = AgentWorkState.Done;
        currentWork = null;
        break;

      case EventKind.RunFailed:
        if (currentWork) {
          currentWork.state = AgentWorkState.Failed;
          currentWork.error = event.payload.error;
        } else {
          entries.push({ kind: TimelineEntryKind.Problem, id, at, text: PROBLEM_LABELS[event.kind], detail: event.payload.error });
        }
        currentWork = null;
        break;

      case EventKind.RunPaused:
        if (currentWork) currentWork.state = AgentWorkState.Done;
        currentWork = null;
        entries.push({ kind: TimelineEntryKind.Paused, id, at, limit: event.payload.limit });
        break;

      case EventKind.ToolCalled:
        if (!TOOLS_WITH_OWN_ENTRY.has(event.payload.name)) {
          (currentWork ??= startWork(event)).steps.push(describeToolCall(event.payload.tool_call_id, event.payload.name, event.payload.args));
        }
        break;

      case EventKind.AgentMessage:
        entries.push({ kind: TimelineEntryKind.AgentMessage, id, at, text: event.payload.text, seq: event.seq });
        break;

      case EventKind.ApprovalRequested: {
        const draft: DraftEntry = {
          kind: TimelineEntryKind.DraftReady,
          id,
          at,
          approvalId: event.payload.approval_id,
          actionRequests: event.payload.action_requests,
          fromMemory: event.payload.from_memory ?? [],
          isAddressFromWeb: event.payload.address_from_web ?? false,
          replySubject: event.payload.reply_subject ?? null,
          fromAddress: event.payload.from_address ?? null,
          isPending: true,
        };
        draftsByApprovalId.set(draft.approvalId, draft);
        entries.push(draft);
        break;
      }

      case EventKind.ApprovalDecided: {
        const draft = draftsByApprovalId.get(event.payload.approval_id);
        if (draft) {
          draft.isPending = false;
          draft.fromAddress = event.payload.from_address ?? draft.fromAddress;
        }
        const decision: DecisionEntry = {
          kind: TimelineEntryKind.Decision,
          id,
          at,
          decision: event.payload.decision,
          via: event.payload.via,
        };
        decisionsByApprovalId.set(event.payload.approval_id, decision);
        entries.push(decision);
        break;
      }

      case EventKind.ApprovalReplaced: {
        const draft = draftsByApprovalId.get(event.payload.approval_id);
        if (draft) draft.isPending = false;
        entries.push({ kind: TimelineEntryKind.DraftWithdrawn, id, at });
        break;
      }

      case EventKind.StepSuggested:
        entries.push({
          kind: TimelineEntryKind.StepSuggested,
          id,
          at,
          title: event.payload.title,
          instructions: event.payload.instructions,
          textToPaste: event.payload.text_to_paste,
        });
        break;

      case EventKind.StepFinished:
        entries.push({ kind: TimelineEntryKind.StepFinished, id, at, outcome: event.payload.outcome, note: event.payload.note });
        break;

      case EventKind.ButtonPressed:
        entries.push({
          kind: TimelineEntryKind.ButtonPressed,
          id,
          at,
          button: event.payload.button,
          site: event.payload.site,
          whatHappens: event.payload.what_happens,
        });
        break;

      case EventKind.EmailSent:
        entries.push({ kind: TimelineEntryKind.EmailSent, id, at, to: event.payload.to, subject: event.payload.subject });
        break;

      case EventKind.EmailSendFailed:
        entries.push({
          kind: TimelineEntryKind.EmailFailed,
          id,
          at,
          to: event.payload.to ?? "",
          subject: event.payload.subject ?? "",
          error: event.payload.error,
        });
        break;

      case EventKind.TimerScheduled:
        entries.push({ kind: TimelineEntryKind.FollowUpScheduled, id, at, dueAt: event.payload.due_at, reason: event.payload.reason ?? "" });
        break;

      case EventKind.CaseStatusChanged:
        entries.push({ kind: TimelineEntryKind.StatusChanged, id, at, status: event.payload.status, summary: event.payload.summary });
        break;

      case EventKind.CaseModeChanged:
        entries.push({ kind: TimelineEntryKind.ModeChanged, id, at, mode: event.payload.mode });
        break;

      case EventKind.InputDeadLettered:
        entries.push({ kind: TimelineEntryKind.Problem, id, at, text: PROBLEM_LABELS[event.kind], detail: event.payload.error });
        break;
    }
  }

  // A finished run that only produced messages or drafts needs no "worked on it" line.
  return entries.filter(
    (entry) => !(entry.kind === TimelineEntryKind.AgentWork && entry.state === AgentWorkState.Done && entry.steps.length === 0),
  );
}

function isKnownTool(name: string): name is AgentTool {
  return name in TOOL_STEP_LABELS;
}

function fileNameOf(path: unknown): string {
  return typeof path === "string" ? (path.split("/").pop() ?? path) : "";
}

function siteOf(url: unknown): string {
  return typeof url === "string" && URL.canParse(url) ? new URL(url).hostname.replace(/^www\./, "") : "a page";
}

function describeToolCall(toolCallId: string, name: string, args: Record<string, unknown>): AgentStep {
  const step = (sentence: string, detail?: string): AgentStep => ({ id: toolCallId, sentence, detail });
  if (!isKnownTool(name)) return step(name.replaceAll("_", " "));
  const label = TOOL_STEP_LABELS[name];
  switch (name) {
    case AgentTool.ReadFile:
      if (PLAYBOOK_PATH_PREFIXES.some((prefix) => String(args.file_path).startsWith(prefix))) return step(PLAYBOOK_STEP_LABEL);
      return step(`${label} ${fileNameOf(args.file_path)}`);
    case AgentTool.WriteFile:
    case AgentTool.EditFile:
      return step(`${label} ${fileNameOf(args.file_path)}`);
    case AgentTool.RememberFact:
      return step(`${label} ${String(args.fact ?? "")}`);
    case AgentTool.OpenPage:
      return step(`${label} ${siteOf(args.url)}`);
    case AgentTool.Grep:
      return step(`${label} “${String(args.pattern ?? "")}”`);
    case AgentTool.ReadEmailAttachment:
    case AgentTool.ReadOutlookAttachment:
      return step(`${label} ${String(args.file_name ?? "an attachment")}`);
    case AgentTool.SearchWeb:
      return step(`${label} “${String(args.question ?? "")}”`);
    case AgentTool.SearchMailbox:
    case AgentTool.SearchOutlook:
      return step(`${label} “${String(args.query ?? "")}”`);
    case AgentTool.SearchDrive:
    case AgentTool.SearchCalendar:
      return step(`${label} “${String(args.words ?? "")}”`);
    case AgentTool.Task:
      return step(
        typeof args.subagent_type === "string" ? `${label} (${args.subagent_type})` : label,
        typeof args.description === "string" ? args.description : undefined,
      );
    case AgentTool.WriteTodos: {
      const todos = Array.isArray(args.todos) ? (args.todos as { content?: string }[]) : [];
      return step(label, todos.map((todo) => todo.content).filter(Boolean).join("\n") || undefined);
    }
    default:
      return step(label);
  }
}

function firstLineOf(text: string): string {
  return text.trim().split(/\r?\n/)[0] ?? "";
}

// "Working: Read facts.md" while it runs, "Worked through 4 steps" after, or the failure.
export function agentWorkHeadline(entry: AgentWorkEntry): string {
  const label = AGENT_WORK_LABELS[entry.state];
  const latestStep = entry.steps.at(-1)?.sentence;
  if (entry.state === AgentWorkState.InProgress) return latestStep ? `${label}: ${latestStep}` : label;
  if (entry.state === AgentWorkState.Failed) return label;
  return `${label} ${entry.steps.length} ${entry.steps.length === 1 ? "step" : "steps"}`;
}

export function decisionSentence(decision: Decision, via: InputSource): string {
  return `${DECISION_LABELS[decision]} ${INPUT_SOURCE_LABELS[via]}`;
}

// One line for the home list: the latest thing that happened on the case.
export function summarizeEntry(entry: TimelineEntry): string {
  switch (entry.kind) {
    case TimelineEntryKind.CaseOpened:
      return TIMELINE_LABELS[entry.kind];
    case TimelineEntryKind.CaseSorted:
      return `${TIMELINE_LABELS[entry.kind]} ${CASE_TYPE_LABELS[entry.caseType]}`;
    case TimelineEntryKind.DraftWithdrawn:
      return TIMELINE_LABELS[entry.kind];
    case TimelineEntryKind.StepSuggested:
      return `${TIMELINE_LABELS[entry.kind]}: ${entry.title}`;
    case TimelineEntryKind.StepFinished:
      return `${TIMELINE_LABELS[entry.kind]}: ${STEP_OUTCOME_LABELS[entry.outcome]}`;
    case TimelineEntryKind.UserMessage:
      return `${TIMELINE_LABELS[entry.kind]}: “${firstLineOf(entry.text) || entry.files.map((file) => file.name).join(", ")}”`;
    case TimelineEntryKind.EmailReceived:
      return `${TIMELINE_LABELS[entry.kind]} ${entry.fromAddress}: “${entry.subject || firstLineOf(entry.body)}”`;
    case TimelineEntryKind.FollowUpDue:
      return `${TIMELINE_LABELS[entry.kind]}: ${entry.reason}`;
    case TimelineEntryKind.AgentWork:
      return entry.state === AgentWorkState.Done ? (entry.steps.at(-1)?.sentence ?? AGENT_WORK_LABELS[entry.state]) : agentWorkHeadline(entry);
    case TimelineEntryKind.AgentMessage:
      return `${TIMELINE_LABELS[entry.kind]}: “${firstLineOf(entry.text)}”`;
    case TimelineEntryKind.DraftReady:
      return requestHeadline(entry.actionRequests);
    case TimelineEntryKind.Decision:
      return decisionSentence(entry.decision, entry.via);
    case TimelineEntryKind.ButtonPressed:
      return `${TIMELINE_LABELS[entry.kind]} “${entry.button}” on ${entry.site}`;
    case TimelineEntryKind.EmailSent:
      return `${TIMELINE_LABELS[entry.kind]} “${entry.subject}” to ${entry.to}`;
    case TimelineEntryKind.EmailFailed:
      return `${TIMELINE_LABELS[entry.kind]} “${entry.subject}” to ${entry.to}`;
    case TimelineEntryKind.FollowUpScheduled:
      return entry.reason ? `${TOOL_STEP_LABELS[AgentTool.ScheduleFollowUp]}: ${entry.reason}` : TOOL_STEP_LABELS[AgentTool.ScheduleFollowUp];
    case TimelineEntryKind.StatusChanged:
      return entry.summary || `${TIMELINE_LABELS[entry.kind]} ${CASE_STATUS_LABELS[entry.status]}`;
    case TimelineEntryKind.ModeChanged:
      return `${TIMELINE_LABELS[entry.kind]} ${AGENT_MODE_LABELS[entry.mode].name}`;
    case TimelineEntryKind.Paused:
      return PAUSED_LABELS[entry.limit];
    case TimelineEntryKind.Problem:
      return entry.text;
  }
}

type SendEmailArgs = { to_address: string; subject: string; body: string };

export function isSendEmail(action: ActionRequest): action is ActionRequest & { args: SendEmailArgs } {
  return action.name === AgentTool.SendEmail;
}

// "Drafted an email to billing@acme.com", "Wants to press “Cancel plan” on streamly.com", or in
// ask mode "Asked to look in your accounts".
export function requestHeadline(actionRequests: ActionRequest[]): string {
  const recipient = draftRecipient({ actionRequests });
  if (recipient) return `${TIMELINE_LABELS[TimelineEntryKind.DraftReady]} ${recipient}`;
  const button = actionRequests.find((action) => action.name === AgentTool.PressFinalButton);
  if (button) return `${TOOL_STEP_LABELS[AgentTool.PressFinalButton]} “${button.args.button}” on ${button.args.site}`;
  return LOOKUP_REQUEST_LABEL;
}

export function approvalQuestion(action: ActionRequest): string {
  switch (action.name) {
    case AgentTool.SendEmail:
      return "Send this email?";
    case AgentTool.PressFinalButton:
      return `Press “${action.args.button}” on ${action.args.site}?`;
    case AgentTool.OpenPage:
      return `Open ${siteOf(action.args.url)}?`;
    case AgentTool.SearchWeb:
      return "Search the web for this?";
    default:
      return "Let the agent look this up?";
  }
}

export function draftRecipient(draft: { actionRequests: ActionRequest[] }): string {
  const email = draft.actionRequests.find(isSendEmail);
  return email ? email.args.to_address : "";
}

export function draftSubject(draft: { actionRequests: ActionRequest[] }): string {
  const email = draft.actionRequests.find(isSendEmail);
  return email ? email.args.subject : "";
}

// Groups entries by the reader's calendar day, oldest first.
export function groupEntriesByDay(entries: TimelineEntry[]): { dayKey: string; entries: TimelineEntry[] }[] {
  const days: { dayKey: string; entries: TimelineEntry[] }[] = [];
  for (const entry of entries) {
    const dayKey = new Date(entry.at).toDateString();
    const currentDay = days.at(-1);
    if (currentDay?.dayKey === dayKey) currentDay.entries.push(entry);
    else days.push({ dayKey, entries: [entry] });
  }
  return days;
}
