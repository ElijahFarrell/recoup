import { CONNECTION_STATUS_LABELS, ConnectionStatus } from "@/lib/constants";
import styles from "./ConnectionIndicator.module.css";

const DOT_STYLES: Record<ConnectionStatus, string> = {
  [ConnectionStatus.Connecting]: styles.waiting,
  [ConnectionStatus.Live]: styles.live,
  [ConnectionStatus.Reconnecting]: styles.waiting,
  [ConnectionStatus.Offline]: styles.offline,
};

// Quiet when all is well; says what's wrong when it isn't.
export function ConnectionIndicator({ status }: { status: ConnectionStatus }) {
  const isLive = status === ConnectionStatus.Live;
  return (
    <span className={`${styles.indicator} ${isLive ? styles.quiet : ""}`} role="status" aria-live="polite">
      <span className={`${styles.dot} ${DOT_STYLES[status]}`} aria-hidden />
      <span className={styles.label}>{CONNECTION_STATUS_LABELS[status]}</span>
    </span>
  );
}
