"use client";

import Link from "next/link";
import { useState } from "react";
import type { PendingApproval } from "@/lib/caseDigest";
import {
  DECIDE_ERROR_MESSAGE,
  DECISION_ACTION_LABELS,
  DECISION_PENDING_LABELS,
  Decision,
  Hotkey,
} from "@/lib/constants";
import { formatMoney, formatTimeAgo } from "@/lib/format";
import { routes } from "@/lib/routes";
import { EmailSheet } from "./EmailSheet";
import { Kbd } from "./Kbd";
import styles from "./ApprovalLetter.module.css";

type ApprovalLetterProps = {
  approval: PendingApproval;
  caseContext?: { title: string; amountAtStake: number | null };
  pendingDecision?: Decision;
  hasDecideError: boolean;
  isRejecting: boolean;
  now: number;
  onApprove: () => void;
  onReject: (note: string) => void;
  onStartRejecting: () => void;
  onStopRejecting: () => void;
};

export function ApprovalLetter({
  approval,
  caseContext,
  pendingDecision,
  hasDecideError,
  isRejecting,
  now,
  onApprove,
  onReject,
  onStartRejecting,
  onStopRejecting,
}: ApprovalLetterProps) {
  const isDeciding = pendingDecision !== undefined;

  return (
    <article className={styles.letter} aria-label="Draft waiting for your approval">
      {caseContext && (
        <p className={styles.context}>
          <Link href={routes.case(approval.caseId)} className={styles.caseLink}>
            {caseContext.title}
          </Link>
          {caseContext.amountAtStake !== null && <span>{formatMoney(caseContext.amountAtStake)}</span>}
        </p>
      )}

      <div className={styles.sheets}>
        {approval.actionRequests.map((action, index) => (
          <EmailSheet key={index} action={action} />
        ))}
      </div>

      {isRejecting ? (
        <RejectForm isPending={pendingDecision === Decision.Reject} onReject={onReject} onCancel={onStopRejecting} />
      ) : (
        <div className={styles.actions}>
          <button type="button" className="button button-primary" onClick={onApprove} disabled={isDeciding}>
            {pendingDecision === Decision.Approve ? DECISION_PENDING_LABELS[Decision.Approve] : DECISION_ACTION_LABELS[Decision.Approve]}
            <Kbd>{Hotkey.Approve}</Kbd>
          </button>
          <button type="button" className="button button-quiet" onClick={onStartRejecting} disabled={isDeciding}>
            {DECISION_ACTION_LABELS[Decision.Reject]}
            <Kbd>{Hotkey.Reject}</Kbd>
          </button>
          <span className={styles.drafted}>
            Drafted <time dateTime={approval.requestedAt}>{formatTimeAgo(approval.requestedAt, now)}</time>
          </span>
        </div>
      )}

      {hasDecideError && (
        <p role="alert" className={styles.error}>
          {DECIDE_ERROR_MESSAGE}
        </p>
      )}
    </article>
  );
}

function RejectForm({
  isPending,
  onReject,
  onCancel,
}: {
  isPending: boolean;
  onReject: (note: string) => void;
  onCancel: () => void;
}) {
  const [note, setNote] = useState("");

  const submit = () => onReject(note.trim());

  return (
    <form
      className={styles.rejectForm}
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <label htmlFor="reject-note" className={styles.rejectLabel}>
        What should change? Chase reads your note and revises the draft.
      </label>
      <textarea
        id="reject-note"
        className="field"
        rows={2}
        autoFocus
        placeholder="Optional. For example: mention the claim number, and keep it shorter."
        value={note}
        onChange={(event) => setNote(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Escape") onCancel();
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            submit();
          }
        }}
      />
      <div className={styles.actions}>
        <button type="submit" className="button button-primary" disabled={isPending}>
          {isPending ? DECISION_PENDING_LABELS[Decision.Reject] : "Reject draft"}
        </button>
        <button type="button" className="button button-bare" onClick={onCancel} disabled={isPending}>
          Keep the draft
        </button>
      </div>
    </form>
  );
}
