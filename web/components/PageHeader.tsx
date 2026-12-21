import { SidebarTrigger } from "@/components/ui/sidebar";
import type { ConnectionStatus } from "@/lib/constants";
import { ConnectionIndicator } from "./ConnectionIndicator";

type PageHeaderProps = { title: string; connection?: ConnectionStatus; children?: React.ReactNode };

export function PageHeader({ title, connection, children }: PageHeaderProps) {
  return (
    <header className="flex h-12 shrink-0 items-center gap-2 border-b px-3">
      <SidebarTrigger />
      <h1 className="truncate text-sm font-medium">{title}</h1>
      {children}
      <div className="ml-auto shrink-0">{connection && <ConnectionIndicator status={connection} />}</div>
    </header>
  );
}
