"use client";

import { useState } from "react";
import {
  AgentWorkState,
  CASE_STATUS_LABELS,
  INPUT_SOURCE_LABELS,
  TIMELINE_LABELS,
  TimelineEntryKind,
} from "@/lib/constants";
import { formatClockTime, formatDate, formatDayHeading, formatDaysUntil, formatFullDateTime } from "@/lib/format";
import {
  agentWorkHeadline,
  decisionSentence,
  draftRecipient,
  draftSubject,
  groupEntriesByDay,
  type AgentWorkEntry,
  type TimelineEntry,
} from "@/lib/timeline";
import { EmailSheet } from "./EmailSheet";
import styles from "./Timeline.module.css";

// Older entries fold away so a weeks-long case still opens on what's recent.
const RECENT_ENTRY_COUNT = 40;

export function Timeline({ entries, now }: { entries: TimelineEntry[]; now: number }) {
  const [showEverything, setShowEverything] = useState(false);
  const hiddenCount = showEverything ? 0 : Math.max(0, entries.length - RECENT_ENTRY_COUNT);
  const days = groupEntriesByDay(entries.slice(hiddenCount));

  return (
    <section aria-labelledby="activity-heading" className={styles.timeline}>
      <h2 id="activity-heading" className={styles.heading}>
        Activity
      </h2>
      {hiddenCount > 0 && (
        <button type="button" className={`button button-bare ${styles.showEarlier}`} onClick={() => setShowEverything(true)}>
          Show {hiddenCount} earlier {hiddenCount === 1 ? "update" : "updates"}
        </button>
      )}
      {days.map((day) => (
        <div key={day.dayKey} className={styles.day}>
          <h3 className={styles.dayHeading}>{formatDayHeading(day.entries[0].at, now)}</h3>
          <ol className={styles.entries}>
            {day.entries.map((entry) => (
              <li key={entry.id} className={styles.entry}>
                <time dateTime={entry.at} title={formatFullDateTime(entry.at)} className={styles.time}>
                  {formatClockTime(entry.at)}
                </time>
                <div className={styles.body}>
                  <EntryBody entry={entry} now={now} />
                </div>
              </li>
            ))}
          </ol>
        </div>
      ))}
    </section>
  );
}

function EntryBody({ entry, now }: { entry: TimelineEntry; now: number }) {
  switch (entry.kind) {
    case TimelineEntryKind.CaseOpened:
      return <p className={styles.event}>{TIMELINE_LABELS[entry.kind]}</p>;

    case TimelineEntryKind.UserMessage:
      return (
        <>
          <p className={styles.speaker}>
            {TIMELINE_LABELS[entry.kind]} <span className={styles.aside}>{INPUT_SOURCE_LABELS[entry.source]}</span>
          </p>
          <p className={styles.words}>{entry.text}</p>
        </>
      );

    case TimelineEntryKind.AgentMessage:
      return (
        <>
          <p className={styles.speaker}>{TIMELINE_LABELS[entry.kind]}</p>
          <p className={styles.words}>{entry.text}</p>
        </>
      );

    case TimelineEntryKind.EmailReceived:
      return (
        <>
          <p className={styles.speaker}>
            {TIMELINE_LABELS[entry.kind]} <span className={styles.aside}>{entry.fromAddress}</span>
          </p>
          <div className={styles.inbound}>
            {entry.subject && <p className={styles.inboundSubject}>{entry.subject}</p>}
            <p className={styles.words}>{entry.body}</p>
          </div>
        </>
      );

    case TimelineEntryKind.FollowUpDue:
      return (
        <p className={styles.event}>
          {TIMELINE_LABELS[entry.kind]}
          {entry.reason && <span className={styles.aside}>{entry.reason}</span>}
        </p>
      );

    case TimelineEntryKind.AgentWork:
      return <AgentWork entry={entry} />;

    case TimelineEntryKind.DraftReady:
      return entry.isPending ? (
        <p className={styles.event}>
          {TIMELINE_LABELS[entry.kind]} {draftRecipient(entry)}{" "}
          <a href="#waiting-on-you" className={styles.yourMove}>
            Waiting for your approval
          </a>
        </p>
      ) : (
        <details className={styles.disclosure}>
          <summary className={styles.event}>
            {TIMELINE_LABELS[entry.kind]} {draftRecipient(entry)}
            <span className={styles.chevron} aria-hidden />
            <span className={styles.aside}>{draftSubject(entry)}</span>
          </summary>
          <div className={styles.draftSheets}>
            {entry.actionRequests.map((action, index) => (
              <EmailSheet key={index} action={action} compact />
            ))}
          </div>
        </details>
      );

    case TimelineEntryKind.Decision:
      return (
        <>
          <p className={`${styles.event} ${styles.decision}`}>{decisionSentence(entry.decision, entry.via)}</p>
          {entry.note && <p className={styles.note}>{entry.note}</p>}
        </>
      );

    case TimelineEntryKind.EmailSent:
      return (
        <p className={`${styles.event} ${styles.sent}`}>
          {TIMELINE_LABELS[entry.kind]} “{entry.subject}” to {entry.to}
        </p>
      );

    case TimelineEntryKind.EmailFailed:
      return (
        <p className={`${styles.event} ${styles.problem}`}>
          {TIMELINE_LABELS[entry.kind]} “{entry.subject}” to {entry.to}
          {entry.error && <span className={styles.aside}>{entry.error}</span>}
        </p>
      );

    case TimelineEntryKind.FollowUpScheduled:
      return (
        <p className={styles.event}>
          {TIMELINE_LABELS[entry.kind]}{" "}
          <time dateTime={entry.dueAt}>{formatDate(entry.dueAt, now)}</time>, {formatDaysUntil(entry.dueAt, now)}
          {entry.reason && <span className={styles.aside}>{entry.reason}</span>}
        </p>
      );

    case TimelineEntryKind.StatusChanged:
      return (
        <>
          <p className={styles.event}>
            {TIMELINE_LABELS[entry.kind]} {CASE_STATUS_LABELS[entry.status]}
          </p>
          {entry.summary && <p className={styles.summary}>{entry.summary}</p>}
        </>
      );

    case TimelineEntryKind.Problem:
      return (
        <p className={`${styles.event} ${styles.problem}`}>
          {entry.text}
          {entry.detail && <span className={styles.aside}>{entry.detail}</span>}
        </p>
      );
  }
}

function AgentWork({ entry }: { entry: AgentWorkEntry }) {
  const isWorking = entry.state === AgentWorkState.InProgress;
  const summary = agentWorkHeadline(entry);

  if (entry.steps.length === 0 && !entry.error) {
    return (
      <p className={`${styles.work} ${isWorking ? styles.working : ""}`} aria-live="polite">
        {summary}
      </p>
    );
  }

  return (
    <details className={styles.disclosure}>
      <summary
        className={`${styles.work} ${isWorking ? styles.working : ""} ${entry.state === AgentWorkState.Failed ? styles.problem : ""}`}
        aria-live={isWorking ? "polite" : undefined}
      >
        {summary}
        <span className={styles.chevron} aria-hidden />
      </summary>
      <ol className={styles.steps}>
        {entry.steps.map((step, index) => (
          <li key={`${step.id}-${index}`}>
            {step.sentence}
            {step.detail && <span className={styles.stepDetail}>{step.detail}</span>}
          </li>
        ))}
        {entry.error && <li className={styles.problem}>{entry.error}</li>}
      </ol>
    </details>
  );
}
