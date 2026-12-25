import { ThumbsDownIcon, ThumbsUpIcon } from "lucide-react";
import { ItemContent, ItemDescription, ItemMedia, ItemTitle } from "@/components/ui/item";
import type { Report } from "@/lib/api";
import { type AgentTool, CASE_TYPE_LABELS, Rating, RATING_LABELS, TOOL_STEP_LABELS } from "@/lib/constants";
import { formatFullDateTime } from "@/lib/format";

// What there always is: the thumb, the note and the basics. Goes inside an Item.
export function ReportSummary({ report }: { report: Report }) {
  const Icon = report.rating === Rating.Up ? ThumbsUpIcon : ThumbsDownIcon;
  const steps = report.tools.map((tool) => TOOL_STEP_LABELS[tool as AgentTool] ?? tool);
  return (
    <>
      <ItemMedia variant="icon">
        <Icon aria-label={RATING_LABELS[report.rating].name} />
      </ItemMedia>
      <ItemContent>
        <ItemTitle className="line-clamp-none whitespace-pre-wrap">{report.note || "No note"}</ItemTitle>
        <ItemDescription className="line-clamp-none">
          {report.person}, {formatFullDateTime(report.updated_at)}. About {CASE_TYPE_LABELS[report.case_type]}
          {report.is_shared ? ", case shared." : ", case not shared."}
        </ItemDescription>
        {steps.length > 0 && <ItemDescription className="line-clamp-none">Just before: {steps.join(", ")}</ItemDescription>}
      </ItemContent>
    </>
  );
}
