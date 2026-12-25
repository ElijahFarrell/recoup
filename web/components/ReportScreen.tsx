"use client";

import { Item } from "@/components/ui/item";
import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from "@/components/ui/message-scroller";
import { useNow } from "@/hooks/useNow";
import { useReport } from "@/hooks/useReports";
import { PageHeader } from "./PageHeader";
import { ReportSummary } from "./ReportSummary";
import { ReportsUnavailable } from "./ReportsUnavailable";
import { Timeline } from "./Timeline";

// One person's feedback, and the copy of the case if they shared it. The rated answer is the last one.
export function ReportScreen({ reportId }: { reportId: string }) {
  const { report, timeline, isError } = useReport(reportId);
  const now = useNow();
  return (
    <>
      <PageHeader title="Feedback" />
      {isError && <ReportsUnavailable />}
      {report && (
        <div className="mx-auto w-full max-w-3xl shrink-0 px-4 pt-6">
          <Item variant="muted">
            <ReportSummary report={report} />
          </Item>
        </div>
      )}
      {timeline && (
        <MessageScrollerProvider defaultScrollPosition="end">
          <MessageScroller className="min-h-0 flex-1">
            <MessageScrollerViewport>
              <MessageScrollerContent className="mx-auto w-full max-w-3xl px-4 py-6">
                <Timeline entries={timeline} now={now} />
              </MessageScrollerContent>
            </MessageScrollerViewport>
            <MessageScrollerButton />
          </MessageScroller>
        </MessageScrollerProvider>
      )}
    </>
  );
}
