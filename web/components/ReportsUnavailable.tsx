import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";

export function ReportsUnavailable() {
  return (
    <Empty>
      <EmptyHeader>
        <EmptyTitle>Nothing to see here</EmptyTitle>
        <EmptyDescription>This is only for the person who runs Recoup, or the feedback was taken back.</EmptyDescription>
      </EmptyHeader>
    </Empty>
  );
}
