"use client";

import Link from "next/link";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Item, ItemGroup } from "@/components/ui/item";
import { useReports } from "@/hooks/useReports";
import { routes } from "@/lib/routes";
import { PageHeader } from "./PageHeader";
import { ReportSummary } from "./ReportSummary";
import { ReportsUnavailable } from "./ReportsUnavailable";

export function ReportList() {
  const { data: reports, isError } = useReports();
  return (
    <>
      <PageHeader title="Feedback" />
      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
        {isError && <ReportsUnavailable />}
        {reports?.length === 0 && (
          <Empty>
            <EmptyHeader>
              <EmptyTitle>No feedback yet</EmptyTitle>
              <EmptyDescription>When someone rates an answer, it shows up here.</EmptyDescription>
            </EmptyHeader>
          </Empty>
        )}
        {reports && reports.length > 0 && (
          <ItemGroup className="mx-auto w-full max-w-3xl px-4 py-8">
            {reports.map((report) => (
              <Item key={report.id} variant="outline" render={<Link href={routes.report(report.id)} />}>
                <ReportSummary report={report} />
              </Item>
            ))}
          </ItemGroup>
        )}
      </div>
    </>
  );
}
