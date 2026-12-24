import { Button } from "@/components/ui/button";
import { Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle } from "@/components/ui/item";
import { useConnect, useDisconnect } from "@/hooks/useConnectors";
import type { Connector } from "@/lib/api";
import { CONNECTOR_LABELS } from "@/lib/constants";
import { ConnectorLogo } from "./ConnectorLogo";

type ConnectorTileProps = { connector: Connector; canConnect: boolean; canDisconnect: boolean };

export function ConnectorTile({ connector: { name, connected }, canConnect, canDisconnect }: ConnectorTileProps) {
  const connect = useConnect();
  const disconnect = useDisconnect();
  const label = CONNECTOR_LABELS[name];
  // Still "opening" after it succeeds, because the browser is on its way to the sign-in page.
  const isOpening = connect.isPending || connect.isSuccess;

  return (
    <Item role="listitem" className="flex-nowrap px-0">
      <ItemMedia>
        <ConnectorLogo name={name} />
      </ItemMedia>
      <ItemContent className="min-w-0 gap-0.5">
        <ItemTitle>{label.name}</ItemTitle>
        <ItemDescription>{label.use}</ItemDescription>
        {(connect.isError || disconnect.isError) && (
          <p role="alert" className="text-sm text-destructive">
            That didn&apos;t work. Try again.
          </p>
        )}
      </ItemContent>
      <ItemActions>
        {!connected ? (
          <Button
            variant="secondary"
            size="sm"
            className="rounded-full"
            aria-label={`Connect ${label.name}`}
            disabled={!canConnect || isOpening}
            onClick={() => connect.mutate({ name })}
          >
            {isOpening ? "Opening…" : "Connect"}
          </Button>
        ) : canDisconnect ? (
          <Button
            variant="ghost"
            size="sm"
            className="rounded-full"
            aria-label={`Disconnect ${label.name}`}
            disabled={disconnect.isPending}
            onClick={() => disconnect.mutate(name)}
          >
            {disconnect.isPending ? "Disconnecting…" : "Disconnect"}
          </Button>
        ) : (
          <span className="px-2.5 text-sm text-muted-foreground">Connected</span>
        )}
      </ItemActions>
    </Item>
  );
}
