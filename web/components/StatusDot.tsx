import { AgentStatus } from "@/lib/constants";
import { cn } from "@/lib/utils";

// Amber: your move. Red: broken. Pulsing: the agent is working right now. Green: money back.
const DOT_STYLES: Record<AgentStatus, string> = {
  [AgentStatus.WaitingOnYou]: "bg-amber-500",
  [AgentStatus.NeedsAttention]: "bg-destructive",
  [AgentStatus.Working]: "animate-pulse bg-blue-500 motion-reduce:animate-none",
  [AgentStatus.Paused]: "border border-amber-500",
  [AgentStatus.Queued]: "border border-blue-500",
  [AgentStatus.FollowUpScheduled]: "border border-muted-foreground",
  [AgentStatus.WaitingOnThem]: "border border-muted-foreground",
  [AgentStatus.Idle]: "bg-muted-foreground/40",
  [AgentStatus.Won]: "bg-emerald-500",
  [AgentStatus.Closed]: "bg-muted-foreground/40",
};

export function StatusDot({ status }: { status: AgentStatus }) {
  return <span className={cn("size-2 shrink-0 rounded-full", DOT_STYLES[status])} aria-hidden />;
}
