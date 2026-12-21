import { CONNECTION_STATUS_LABELS, ConnectionStatus } from "@/lib/constants";
import { cn } from "@/lib/utils";

const DOT_STYLES: Record<ConnectionStatus, string> = {
  [ConnectionStatus.Connecting]: "bg-amber-500",
  [ConnectionStatus.Live]: "bg-emerald-500",
  [ConnectionStatus.Reconnecting]: "bg-amber-500",
  [ConnectionStatus.Offline]: "bg-destructive",
};

export function ConnectionIndicator({ status }: { status: ConnectionStatus }) {
  return (
    <span className="flex items-center gap-1.5 text-xs text-muted-foreground" role="status" aria-live="polite">
      <span className={cn("size-1.5 rounded-full", DOT_STYLES[status])} aria-hidden />
      {CONNECTION_STATUS_LABELS[status]}
    </span>
  );
}
