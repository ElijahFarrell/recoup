import { UnplugIcon } from "lucide-react";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { API_URL, IS_API_LOCAL } from "@/lib/config";

export function ApiUnreachable() {
  return (
    <Empty>
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <UnplugIcon />
        </EmptyMedia>
        <EmptyTitle>Can&apos;t reach Recoup</EmptyTitle>
        <EmptyDescription>
          Nothing answered at <code>{API_URL}</code>.{" "}
          {IS_API_LOCAL && (
            <>
              Start the API with <code>uv run recoup serve</code>.{" "}
            </>
          )}
          This page keeps trying and fills in as soon as it&apos;s up.
        </EmptyDescription>
      </EmptyHeader>
    </Empty>
  );
}
