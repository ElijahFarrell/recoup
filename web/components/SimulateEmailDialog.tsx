"use client";

import { useRef, useState } from "react";
import { useSimulateInboundEmail } from "@/hooks/useCaseMutations";
import styles from "./SimulateEmailDialog.module.css";

const DEFAULT_FROM_ADDRESS = "billing@acme-health.example";

type SimulateEmailDialogProps = {
  caseId: string;
  // Prefilled as a reply to the last email the agent sent, when there is one.
  lastEmailSent: { to: string; subject: string } | null;
};

// Developer tool: drop an email into the case as if the other side had replied. Stands in for
// the Composio Gmail trigger, through the same webhook.
export function SimulateEmailDialog({ caseId, lastEmailSent }: SimulateEmailDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const simulateEmail = useSimulateInboundEmail(caseId);
  const [fromAddress, setFromAddress] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");

  const open = () => {
    setFromAddress(lastEmailSent?.to ?? DEFAULT_FROM_ADDRESS);
    setSubject(lastEmailSent ? `Re: ${lastEmailSent.subject}` : "");
    setBody("");
    simulateEmail.reset();
    dialogRef.current?.showModal();
  };

  return (
    <>
      <p className={styles.devTools}>
        Developer tools{" "}
        <button type="button" className="button button-bare" onClick={open}>
          Simulate an inbound email
        </button>
      </p>
      <dialog ref={dialogRef} className={styles.dialog} aria-labelledby="simulate-email-heading">
        <form
          method="dialog"
          className={styles.form}
          onSubmit={(event) => {
            event.preventDefault();
            simulateEmail.mutate({ fromAddress, subject, body }, { onSuccess: () => dialogRef.current?.close() });
          }}
        >
          <h2 id="simulate-email-heading" className={styles.heading}>
            Simulate an inbound email
          </h2>
          <p className={styles.explainer}>It arrives through the email webhook, as if the other side had replied.</p>
          <label className={styles.label}>
            From
            <input className="field" type="email" required value={fromAddress} onChange={(event) => setFromAddress(event.target.value)} />
          </label>
          <label className={styles.label}>
            Subject
            <input className="field" value={subject} onChange={(event) => setSubject(event.target.value)} />
          </label>
          <label className={styles.label}>
            Body
            <textarea
              className={`field ${styles.body}`}
              rows={5}
              required
              placeholder="We've removed the duplicate charge. Your corrected balance is $340."
              value={body}
              onChange={(event) => setBody(event.target.value)}
            />
          </label>
          {simulateEmail.isError && (
            <p role="alert" className={styles.error}>
              The webhook didn&apos;t accept it: {simulateEmail.error.message}
            </p>
          )}
          <div className={styles.actions}>
            <button type="button" className="button button-bare" onClick={() => dialogRef.current?.close()}>
              Cancel
            </button>
            <button type="submit" className="button button-primary" disabled={simulateEmail.isPending}>
              {simulateEmail.isPending ? "Delivering…" : "Deliver to case"}
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}
