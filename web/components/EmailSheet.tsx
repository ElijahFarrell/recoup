import type { ActionRequest } from "@/lib/api";
import { isSendEmail } from "@/lib/timeline";
import styles from "./EmailSheet.module.css";

// A draft that would go out in your name, on paper, exactly as it would be sent.
export function EmailSheet({ action, compact = false }: { action: ActionRequest; compact?: boolean }) {
  const className = `${styles.sheet} ${compact ? styles.compact : ""}`;

  if (!isSendEmail(action)) {
    // Only send_email is gated today; show anything else as plain fields.
    return (
      <div className={className}>
        <dl className={styles.envelope}>
          {Object.entries(action.args).map(([field, value]) => (
            <div key={field} className={styles.envelopeRow}>
              <dt>{field.replaceAll("_", " ")}</dt>
              <dd>{typeof value === "string" ? value : JSON.stringify(value)}</dd>
            </div>
          ))}
        </dl>
      </div>
    );
  }

  return (
    <div className={className}>
      <dl className={styles.envelope}>
        <div className={styles.envelopeRow}>
          <dt>To</dt>
          <dd>{action.args.to_address}</dd>
        </div>
        <div className={styles.envelopeRow}>
          <dt>Subject</dt>
          <dd className={styles.subject}>{action.args.subject}</dd>
        </div>
      </dl>
      <p className={styles.body}>{action.args.body}</p>
    </div>
  );
}
