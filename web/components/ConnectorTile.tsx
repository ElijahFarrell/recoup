import { Button } from "@/components/ui/button";
import { Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle } from "@/components/ui/item";
import { Skeleton } from "@/components/ui/skeleton";
import { useConnect, useDisconnect } from "@/hooks/useConnectors";
import { ApiError, type Connector } from "@/lib/api";
import { CONNECTOR_LABELS } from "@/lib/constants";
import { ConnectorLogo } from "./ConnectorLogo";
import { EmailAccounts } from "./EmailAccounts";

type ConnectorTileProps = { connector: Connector; isLoading: boolean; canConnect: boolean; canDisconnect: boolean };

export function ConnectorTile({ connector, isLoading, canConnect, canDisconnect }: ConnectorTileProps) {
  const { name, connected, addresses } = connector;
  const connect = useConnect();
  const disconnect = useDisconnect();
  const label = CONNECTOR_LABELS[name];
  // Still "opening" after it succeeds, because the browser is on its way to the sign-in page.
  const isOpening = connect.isPending || connect.isSuccess;
  const isListingAccounts = addresses.length > 0;

  return (
    <div role="listitem">
      <Item className="flex-nowrap items-start px-0">
        <ItemMedia>
          <ConnectorLogo name={name} />
        </ItemMedia>
        <ItemContent className="min-w-0 gap-0.5">
          <ItemTitle>{label.name}</ItemTitle>
          <ItemDescription>{label.use}</ItemDescription>
          {(connect.isError || disconnect.isError) && (
            <p role="alert" className="text-sm text-destructive">
              {(connect.error instanceof ApiError && connect.error.detail) || "That didn’t work. Try again."}
            </p>
          )}
        </ItemContent>
        <ItemActions>
          {isLoading ? (
            <Skeleton className="h-7 w-20 rounded-full" />
          ) : !connected || isListingAccounts ? (
            <Button
              variant="secondary"
              size="sm"
              className="rounded-full"
              aria-label={connected ? `Add another ${label.name} account` : `Connect ${label.name}`}
              disabled={!canConnect || isOpening}
              onClick={() => connect.mutate({ name })}
            >
              {isOpening ? "Opening…" : connected ? "Add another" : "Connect"}
            </Button>
          ) : canDisconnect ? (
            <Button
              variant="ghost"
              size="sm"
              className="rounded-full"
              aria-label={`Disconnect ${label.name}`}
              disabled={disconnect.isPending}
              onClick={() => disconnect.mutate({ name })}
            >
              {disconnect.isPending ? "Disconnecting…" : "Disconnect"}
            </Button>
          ) : (
            <span className="px-2.5 text-sm text-muted-foreground">Connected</span>
          )}
        </ItemActions>
      </Item>
      {isListingAccounts && <EmailAccounts connector={connector} />}
    </div>
  );
}
