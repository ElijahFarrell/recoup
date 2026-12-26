"use client";

import {
  BellIcon,
  CalendarClockIcon,
  CircleAlertIcon,
  CirclePauseIcon,
  CircleCheckIcon,
  CircleXIcon,
  FlagIcon,
  GaugeIcon,
  FolderOpenIcon,
  HandIcon,
  ListChecksIcon,
  type LucideIcon,
  MailIcon,
  MousePointerClickIcon,
  RouteIcon,
  SendIcon,
  SparklesIcon,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Bubble, BubbleContent } from "@/components/ui/bubble";
import { Button } from "@/components/ui/button";
import { Message, MessageContent, MessageHeader } from "@/components/ui/message";
import { MessageScrollerItem } from "@/components/ui/message-scroller";
import { Separator } from "@/components/ui/separator";
import {
  Trace,
  TraceCollapsible,
  TraceCollapsibleContent,
  TraceCollapsibleTrigger,
  TraceIcon,
  TraceLine,
  TraceTitle,
} from "@/components/ui/trace";
import { AgentWorkState, CASE_STATUS_LABELS, Decision, INPUT_SOURCE_LABELS, StepOutcome, TIMELINE_LABELS, TimelineEntryKind } from "@/lib/constants";
import { formatClockTime, formatDate, formatDayHeading, formatDaysUntil, formatFullDateTime } from "@/lib/format";
import {
  agentWorkHeadline,
  decisionSentence,
  groupEntriesByDay,
  isSendEmail,
  summarizeEntry,
  type AgentWorkEntry,
  type TimelineEntry,
} from "@/lib/timeline";
import { routes } from "@/lib/routes";
import { AgentReply } from "./AgentReply";
import { SentFiles } from "./AttachmentList";
import { EmailDraft } from "./EmailDraft";
import { LinkedText } from "./LinkedText";
import { ReplyFeedback } from "./ReplyFeedback";

// Older entries fold away so a weeks-long case still opens on what's recent.
const RECENT_ENTRY_COUNT = 40;

// MessageScrollerItem skips laying out off-screen items and guesses their height. Scrolling up to
// one then swaps the guess for the real height, and Firefox and Safari jump by the difference.
const ALWAYS_LAID_OUT = "[content-visibility:visible]";

// With `ratedCaseId`, each reply of that case's agent can be rated.
type TimelineProps = { entries: TimelineEntry[]; now: number; ratedCaseId?: string };

// The case so far: what people said as messages, what the agent did as trace lines between them.
// Renders MessageScrollerItems, so it must sit inside a MessageScrollerContent.
export function Timeline({ entries, now, ratedCaseId }: TimelineProps) {
  const [showEverything, setShowEverything] = useState(false);
  const hiddenCount = showEverything ? 0 : Math.max(0, entries.length - RECENT_ENTRY_COUNT);
  const days = groupEntriesByDay(entries.slice(hiddenCount));

  return (
    <>
      {hiddenCount > 0 && (
        <Button variant="ghost" size="sm" className="self-center" onClick={() => setShowEverything(true)}>
          Show {hiddenCount} earlier {hiddenCount === 1 ? "update" : "updates"}
        </Button>
      )}
      {days.map((day) => (
        <section key={day.dayKey} className="flex flex-col gap-4" aria-label={formatDayHeading(day.entries[0].at, now)}>
          <div className="flex items-center gap-3 text-xs text-muted-foreground" aria-hidden>
            <Separator className="flex-1" />
            {formatDayHeading(day.entries[0].at, now)}
            <Separator className="flex-1" />
          </div>
          {day.entries.map((entry) => (
            <MessageScrollerItem
              key={entry.id}
              messageId={entry.id}
              title={formatFullDateTime(entry.at)}
              className={ALWAYS_LAID_OUT}
            >
              <EntryBody entry={entry} now={now} ratedCaseId={ratedCaseId} />
            </MessageScrollerItem>
          ))}
        </section>
      ))}
    </>
  );
}

function EntryBody({ entry, now, ratedCaseId }: { entry: TimelineEntry; now: number; ratedCaseId?: string }) {
  switch (entry.kind) {
    case TimelineEntryKind.CaseOpened:
      return <EventLine icon={FolderOpenIcon} title={TIMELINE_LABELS[entry.kind]} />;

    case TimelineEntryKind.CaseSorted:
      return (
        <EventLine
          icon={RouteIcon}
          title={summarizeEntry(entry)}
          detail={
            entry.otherCases.length > 0 && (
              <ul>
                {entry.otherCases.map((otherCase) => (
                  <li key={otherCase.id}>
                    Opened its own case for{" "}
                    <Link href={routes.case(otherCase.id)} className="underline underline-offset-4">
                      {otherCase.title}
                    </Link>
                  </li>
                ))}
              </ul>
            )
          }
        />
      );

    case TimelineEntryKind.DraftWithdrawn:
      return <EventLine icon={CircleXIcon} title={summarizeEntry(entry)} />;

    case TimelineEntryKind.StepSuggested:
      return (
        <EventLine
          icon={ListChecksIcon}
          title={summarizeEntry(entry)}
          detail={
            <p className="whitespace-pre-wrap">
              <LinkedText text={[entry.instructions, entry.textToPaste].filter(Boolean).join("\n\n")} />
            </p>
          }
        />
      );

    case TimelineEntryKind.StepFinished:
      return (
        <EventLine
          icon={entry.outcome === StepOutcome.Done ? CircleCheckIcon : CircleAlertIcon}
          title={summarizeEntry(entry)}
          detail={entry.note}
        />
      );

    case TimelineEntryKind.UserMessage:
      return (
        <Message align="end">
          <MessageContent>
            <MessageHeader>
              {INPUT_SOURCE_LABELS[entry.source]} · {formatClockTime(entry.at)}
            </MessageHeader>
            {entry.files.length > 0 && <SentFiles files={entry.files} />}
            {entry.text && (
              <Bubble variant="secondary">
                <BubbleContent className="whitespace-pre-wrap">
                  <LinkedText text={entry.text} />
                </BubbleContent>
              </Bubble>
            )}
          </MessageContent>
        </Message>
      );

    case TimelineEntryKind.AgentMessage:
      return <AgentReply text={entry.text}>{ratedCaseId && <ReplyFeedback caseId={ratedCaseId} eventSeq={entry.seq} />}</AgentReply>;

    case TimelineEntryKind.EmailReceived:
      return (
        <Message>
          <MessageContent>
            <MessageHeader>
              <MailIcon className="mr-1.5 size-3.5" />
              {TIMELINE_LABELS[entry.kind]} {entry.fromAddress} · {formatClockTime(entry.at)}
            </MessageHeader>
            <Bubble variant="outline">
              <BubbleContent className="whitespace-pre-wrap">
                {entry.subject && <span className="mb-1 block font-medium">{entry.subject}</span>}
                {entry.body}
              </BubbleContent>
            </Bubble>
          </MessageContent>
        </Message>
      );

    case TimelineEntryKind.FollowUpDue:
      return <EventLine icon={BellIcon} title={TIMELINE_LABELS[entry.kind]} detail={entry.reason} />;

    case TimelineEntryKind.AgentWork:
      return <AgentWork entry={entry} />;

    case TimelineEntryKind.DraftReady:
      return (
        <EventLine
          icon={entry.actionRequests.some(isSendEmail) ? MailIcon : HandIcon}
          title={summarizeEntry(entry)}
          // While it's pending, the approval card below the timeline shows the draft.
          detail={!entry.isPending && entry.actionRequests.map((action, index) => <EmailDraft key={index} action={action} draft={entry} />)}
        />
      );

    case TimelineEntryKind.Decision:
      return (
        <EventLine
          icon={entry.decision === Decision.Approve ? CircleCheckIcon : CircleXIcon}
          title={decisionSentence(entry.decision, entry.via)}
          detail={entry.note}
        />
      );

    case TimelineEntryKind.ButtonPressed:
      return <EventLine icon={MousePointerClickIcon} title={summarizeEntry(entry)} detail={entry.whatHappens} />;

    case TimelineEntryKind.EmailSent:
      return <EventLine icon={SendIcon} title={`${TIMELINE_LABELS[entry.kind]} “${entry.subject}” to ${entry.to}`} />;

    case TimelineEntryKind.EmailFailed:
      return (
        <EventLine isError icon={CircleAlertIcon} title={`${TIMELINE_LABELS[entry.kind]} “${entry.subject}” to ${entry.to}`} detail={entry.error} />
      );

    case TimelineEntryKind.FollowUpScheduled:
      return (
        <EventLine
          icon={CalendarClockIcon}
          title={`${TIMELINE_LABELS[entry.kind]} ${formatDate(entry.dueAt, now)}, ${formatDaysUntil(entry.dueAt, now)}`}
          detail={entry.reason}
        />
      );

    case TimelineEntryKind.StatusChanged:
      return <EventLine icon={FlagIcon} title={`${TIMELINE_LABELS[entry.kind]} ${CASE_STATUS_LABELS[entry.status]}`} detail={entry.summary} />;

    case TimelineEntryKind.ModeChanged:
      return <EventLine icon={GaugeIcon} title={summarizeEntry(entry)} />;

    case TimelineEntryKind.Paused:
      return <EventLine icon={CirclePauseIcon} title={summarizeEntry(entry)} />;

    case TimelineEntryKind.Problem:
      return <EventLine isError icon={CircleAlertIcon} title={entry.text} detail={entry.detail} />;
  }
}

type EventLineProps = {
  icon: LucideIcon;
  title: string;
  // When there is more to read, the line opens to show it.
  detail?: React.ReactNode;
  status?: React.ComponentProps<typeof TraceLine>["status"];
  isError?: boolean;
};

// One thing that happened, on one quiet line.
function EventLine({ icon: Icon, title, detail, status, isError = false }: EventLineProps) {
  const line = (
    <TraceLine status={isError ? "error" : status}>
      <TraceIcon>
        <Icon />
      </TraceIcon>
      <TraceTitle>{title}</TraceTitle>
    </TraceLine>
  );
  return (
    <Trace>
      {detail ? (
        <TraceCollapsible>
          <TraceCollapsibleTrigger>{line}</TraceCollapsibleTrigger>
          <TraceCollapsibleContent className="text-sm">{detail}</TraceCollapsibleContent>
        </TraceCollapsible>
      ) : (
        line
      )}
    </Trace>
  );
}

function AgentWork({ entry }: { entry: AgentWorkEntry }) {
  const hasDetail = entry.steps.length > 0 || entry.error !== undefined;
  return (
    <EventLine
      icon={SparklesIcon}
      title={agentWorkHeadline(entry)}
      status={entry.state === AgentWorkState.InProgress ? "running" : undefined}
      isError={entry.state === AgentWorkState.Failed}
      detail={
        hasDetail && (
          <ol className="flex flex-col gap-1.5">
            {entry.steps.map((step, index) => (
              <li key={`${step.id}-${index}`}>
                {step.sentence}
                {step.detail && <span className="block whitespace-pre-wrap text-muted-foreground/70">{step.detail}</span>}
              </li>
            ))}
            {entry.error && <li className="text-destructive">{entry.error}</li>}
          </ol>
        )
      }
    />
  );
}
