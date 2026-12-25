import { Button } from "@/components/ui/button";
import { useConnectSlack, useDisconnectSlack } from "@/hooks/useSlack";

export function SlackButton({ isConnected }: { isConnected: boolean }) {
  const connect = useConnectSlack();
  const disconnect = useDisconnectSlack();
  // Still "opening" after it succeeds, because the browser is on its way to Slack.
  const isOpening = connect.isPending || connect.isSuccess;

  return (
    <div className="flex shrink-0 flex-col items-end gap-1 max-sm:items-start">
      {isConnected ? (
        <Button variant="outline" size="sm" disabled={disconnect.isPending} onClick={() => disconnect.mutate()}>
          {disconnect.isPending ? "Disconnecting…" : "Disconnect"}
        </Button>
      ) : (
        <Button variant="outline" size="sm" disabled={isOpening} onClick={() => connect.mutate()}>
          {isOpening ? "Opening…" : "Connect Slack"}
        </Button>
      )}
      {(connect.isError || disconnect.isError) && (
        <p role="alert" className="text-sm text-destructive">
          That didn&apos;t work. Try again.
        </p>
      )}
    </div>
  );
}
