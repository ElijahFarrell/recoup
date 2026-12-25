import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";

type PageMessageProps = { title: string; description: string; children: React.ReactNode };

// A whole page with one thing to say and a way on.
export function PageMessage({ title, description, children }: PageMessageProps) {
  return (
    <main className="flex min-h-svh">
      <Empty>
        <EmptyHeader>
          <EmptyTitle className="text-2xl font-semibold tracking-tight">{title}</EmptyTitle>
          <EmptyDescription>{description}</EmptyDescription>
        </EmptyHeader>
        <EmptyContent className="flex-row justify-center">{children}</EmptyContent>
      </Empty>
    </main>
  );
}
