"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Kbd } from "@/components/ui/kbd";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { PendingApproval } from "@/lib/caseDigest";
import {
  AgentTool,
  DECIDE_ERROR_MESSAGE,
  DECISION_ACTION_LABELS,
  DECISION_PENDING_LABELS,
  Decision,
  Hotkey,
} from "@/lib/constants";
import { formatMoney, formatTimeAgo } from "@/lib/format";
import { routes } from "@/lib/routes";
import { approvalQuestion, isSendEmail } from "@/lib/timeline";
import { EmailDraft } from "./EmailDraft";
import { SendingNotice } from "./SendingNotice";
import { ShowBrowserButton } from "./ShowBrowserButton";

type ApprovalCardProps = {
  approval: PendingApproval;
  fromAddress: string | null;
  caseContext?: { title: string; amountAtStake: number | null };
  pendingDecision?: Decision;
  hasDecideError: boolean;
  isRejecting: boolean;
  now: number;
  onPickFrom: (address: string) => void;
  onApprove: () => void;
  onReject: (note: string) => void;
  onStartRejecting: () => void;
  onStopRejecting: () => void;
  onShowBrowser?: () => void;
};

export function ApprovalCard({
  approval,
  fromAddress,
  caseContext,
  pendingDecision,
  hasDecideError,
  isRejecting,
  now,
  onPickFrom,
  onApprove,
  onReject,
  onStartRejecting,
  onStopRejecting,
  onShowBrowser,
}: ApprovalCardProps) {
  const isDeciding = pendingDecision !== undefined;
  const isEmail = approval.actionRequests.some(isSendEmail);
  const isButton = approval.actionRequests.some((action) => action.name === AgentTool.PressFinalButton);
  const question = approvalQuestion(approval.actionRequests[0]);

  return (
    <Card size="sm" aria-label="Waiting for your approval">
      <CardHeader>
        <CardTitle>
          {caseContext ? (
            <Link href={routes.case(approval.caseId)} className="underline-offset-4 hover:underline">
              {caseContext.title}
            </Link>
          ) : (
            question
          )}
        </CardTitle>
        <CardDescription>
          Asked <time dateTime={approval.requestedAt}>{formatTimeAgo(approval.requestedAt, now)}</time>. Nothing happens
          until you approve it.
        </CardDescription>
        {caseContext && caseContext.amountAtStake !== null && (
          <CardAction className="font-medium tabular-nums">{formatMoney(caseContext.amountAtStake)}</CardAction>
        )}
      </CardHeader>

      <CardContent className="flex flex-col gap-3">
        {caseContext && <p className="text-sm">{question}</p>}
        {approval.actionRequests.map((action, index) => (
          <EmailDraft
            key={index}
            action={action}
            draft={{ ...approval, fromAddress }}
            fromOptions={approval.fromOptions}
            onPickFrom={isDeciding ? undefined : onPickFrom}
          />
        ))}
        {isEmail && <SendingNotice />}
        {isButton && <ShowBrowserButton caseId={approval.caseId} isOnHome={caseContext !== undefined} onShow={onShowBrowser} />}
        {hasDecideError && (
          <Alert variant="destructive">
            <AlertDescription>{DECIDE_ERROR_MESSAGE}</AlertDescription>
          </Alert>
        )}
      </CardContent>

      <CardFooter>
        {isRejecting ? (
          <RejectForm isPending={pendingDecision === Decision.Reject} onReject={onReject} onCancel={onStopRejecting} />
        ) : (
          <div className="flex w-full justify-end gap-2">
            <Button variant="outline" onClick={onStartRejecting} disabled={isDeciding}>
              {DECISION_ACTION_LABELS[Decision.Reject]}
              <ShortcutHint hotkey={Hotkey.Reject} />
            </Button>
            <Button onClick={onApprove} disabled={isDeciding}>
              {pendingDecision === Decision.Approve ? DECISION_PENDING_LABELS[Decision.Approve] : DECISION_ACTION_LABELS[Decision.Approve]}
              <ShortcutHint hotkey={Hotkey.Approve} />
            </Button>
          </div>
        )}
      </CardFooter>
    </Card>
  );
}

// Hidden on touch screens, where there is no keyboard to press.
function ShortcutHint({ hotkey }: { hotkey: Hotkey }) {
  return (
    <Kbd className="bg-current/15 text-current uppercase pointer-coarse:hidden" aria-hidden>
      {hotkey}
    </Kbd>
  );
}

type RejectFormProps = { isPending: boolean; onReject: (note: string) => void; onCancel: () => void };

function RejectForm({ isPending, onReject, onCancel }: RejectFormProps) {
  const [note, setNote] = useState("");
  const submit = () => onReject(note.trim());

  // The form is taller than the buttons it replaces, so it can open below the fold.
  const formRef = useRef<HTMLFormElement>(null);
  useEffect(() => {
    formRef.current?.scrollIntoView({ block: "nearest" });
  }, []);

  return (
    <form
      ref={formRef}
      className="scroll-mb-8 flex w-full flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <Label htmlFor="reject-note">What should change?</Label>
      <Textarea
        id="reject-note"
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
      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={onCancel} disabled={isPending}>
          Back
        </Button>
        <Button type="submit" disabled={isPending}>
          {isPending ? DECISION_PENDING_LABELS[Decision.Reject] : "Reject"}
        </Button>
      </div>
    </form>
  );
}
