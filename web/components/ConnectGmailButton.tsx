import { CheckIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useConnect, useConnectors } from "@/hooks/useConnectors";
import { ConnectFrom, ConnectorName } from "@/lib/constants";

export function ConnectGmailButton() {
  const { hasGmail } = useConnectors();
  const connect = useConnect();
  // Still "opening" after it succeeds, because the browser is on its way to the sign-in page.
  const isOpening = connect.isPending || connect.isSuccess;

  if (hasGmail) {
    return (
      <span className="flex h-7 items-center gap-1.5 text-sm text-muted-foreground">
        <CheckIcon className="size-4" />
        Connected
      </span>
    );
  }
  return (
    <div className="flex flex-col items-end gap-1">
      <Button
        size="sm"
        disabled={hasGmail === undefined || isOpening}
        onClick={() => connect.mutate({ name: ConnectorName.Gmail, connectFrom: ConnectFrom.Home })}
      >
        {isOpening ? "Opening…" : "Connect Gmail"}
      </Button>
      {connect.isError && (
        <p role="alert" className="text-sm text-destructive">
          That didn&apos;t work. Try again.
        </p>
      )}
    </div>
  );
}
