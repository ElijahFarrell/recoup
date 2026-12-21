import { AgentStatus } from "@/lib/constants";
import styles from "./StatusMark.module.css";

// A small glyph per status. Filled means it's someone's move now (green: yours, red: broken);
// a ring means waiting; the breathing dot means the agent is working this second.
const MARK_STYLES: Record<AgentStatus, string> = {
  [AgentStatus.WaitingOnYou]: styles.yours,
  [AgentStatus.NeedsAttention]: styles.broken,
  [AgentStatus.Working]: styles.working,
  [AgentStatus.Queued]: styles.ring,
  [AgentStatus.FollowUpScheduled]: styles.ring,
  [AgentStatus.WaitingOnThem]: styles.ring,
  [AgentStatus.Idle]: styles.dash,
  [AgentStatus.Won]: styles.won,
  [AgentStatus.Closed]: styles.dash,
};

export function StatusMark({ status }: { status: AgentStatus }) {
  return <span className={`${styles.mark} ${MARK_STYLES[status]}`} aria-hidden />;
}
