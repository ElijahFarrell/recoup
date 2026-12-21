import { Badge } from "@/components/ui/badge";
import { AGENT_STATUS_LABELS, type AgentStatus } from "@/lib/constants";
import { StatusDot } from "./StatusDot";

export function StatusBadge({ status }: { status: AgentStatus }) {
  return (
    <Badge variant="outline" className="gap-1.5">
      <StatusDot status={status} />
      {AGENT_STATUS_LABELS[status]}
    </Badge>
  );
}
