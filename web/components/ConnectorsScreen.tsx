"use client";

import { GlobeIcon, ScanSearchIcon } from "lucide-react";
import Link from "next/link";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Item, ItemActions, ItemContent, ItemDescription, ItemGroup, ItemMedia, ItemTitle } from "@/components/ui/item";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { useAgentBrowser, useForgetBrowserLogins } from "@/hooks/useAgentBrowser";
import { useConnect, useConnectors, useDisconnect } from "@/hooks/useConnectors";
import { useScanEmail } from "@/hooks/useFindings";
import type { Connector } from "@/lib/api";
import { CONNECTOR_ICONS } from "@/lib/connectorIcons";
import { CONNECTOR_LABELS } from "@/lib/constants";
import { routes } from "@/lib/routes";
import { PageHeader } from "./PageHeader";

export function ConnectorsScreen() {
  const { connectors, isAvailable, hasGmail, isLoading, isError } = useConnectors();

  return (
    <>
      <PageHeader title="Connectors" />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex w-full max-w-2xl flex-col gap-6 px-4 py-8">
          <p className="text-sm text-pretty text-muted-foreground">
            Your agents look things up in the accounts you connect here. They can read, and nothing else: an email only goes out
            after you approve it.
          </p>
          {isError && (
            <Alert variant="destructive">
              <AlertDescription>Couldn&apos;t check your accounts. Reload the page to try again.</AlertDescription>
            </Alert>
          )}
          {isAvailable === false && (
            <Alert>
              <AlertDescription>This server has no COMPOSIO_API_KEY, so there is nothing to connect yet.</AlertDescription>
            </Alert>
          )}
          {isLoading ? (
            <Skeleton className="h-64 w-full" />
          ) : (
            <ItemGroup>
              {connectors.map((connector) => (
                <ConnectorItem key={connector.name} connector={connector} canConnect={isAvailable === true} />
              ))}
            </ItemGroup>
          )}
          {hasGmail && <ScanEmail />}
          <BrowserLogins />
        </div>
      </div>
    </>
  );
}

function ConnectorItem({ connector, canConnect }: { connector: Connector; canConnect: boolean }) {
  const connect = useConnect();
  const disconnect = useDisconnect();
  const { name, use } = CONNECTOR_LABELS[connector.name];
  const Icon = CONNECTOR_ICONS[connector.name];

  return (
    <Item variant="outline" role="listitem">
      <ItemMedia variant="icon">
        <Icon />
      </ItemMedia>
      <ItemContent>
        <ItemTitle>
          {name}
          {connector.connected && <Badge variant="secondary">Connected</Badge>}
        </ItemTitle>
        <ItemDescription>{use}</ItemDescription>
        {(connect.isError || disconnect.isError) && (
          <p role="alert" className="text-sm text-destructive">
            That didn&apos;t work. Try again.
          </p>
        )}
      </ItemContent>
      <ItemActions>
        {connector.connected ? (
          <Button variant="ghost" size="sm" disabled={disconnect.isPending} onClick={() => disconnect.mutate(connector.name)}>
            {disconnect.isPending ? "Disconnecting…" : "Disconnect"}
          </Button>
        ) : (
          <Button size="sm" disabled={!canConnect || connect.isPending || connect.isSuccess} onClick={() => connect.mutate({ name: connector.name })}>
            {connect.isPending || connect.isSuccess ? "Opening…" : "Connect"}
          </Button>
        )}
      </ItemActions>
    </Item>
  );
}

function ScanEmail() {
  const scan = useScanEmail();
  const found = scan.data?.new_findings;
  return (
    <Item variant="muted">
      <ItemMedia variant="icon">
        <ScanSearchIcon />
      </ItemMedia>
      <ItemContent>
        <ItemTitle>Look for money to get back</ItemTitle>
        <ItemDescription>
          Checks the last 30 days of Gmail for renewals, double charges and missing refunds. It asks before opening a case.
        </ItemDescription>
        <p role="status" className="text-sm empty:hidden">
          {scan.isError && "The scan failed. Try again."}
          {found === 0 && "Nothing new."}
          {found !== undefined && found > 0 && (
            <Link href={routes.home} className="underline underline-offset-4">
              Found {found}. See {found === 1 ? "it" : "them"} on the home page.
            </Link>
          )}
        </p>
      </ItemContent>
      <ItemActions>
        <Button variant="outline" size="sm" disabled={scan.isPending} onClick={() => scan.mutate()}>
          {scan.isPending && <Spinner />}
          {scan.isPending ? "Looking…" : "Scan now"}
        </Button>
      </ItemActions>
    </Item>
  );
}

function BrowserLogins() {
  const browser = useAgentBrowser();
  const forget = useForgetBrowserLogins();
  if (!browser?.available) return null;
  return (
    <Item variant="outline">
      <ItemMedia variant="icon">
        <GlobeIcon />
      </ItemMedia>
      <ItemContent>
        <ItemTitle>Your agents&apos; browser</ItemTitle>
        <ItemDescription className="line-clamp-none">
          For cancelling plans, filling in forms and checking orders on websites. When a site needs a login, you sign in yourself, once.
          Kernel, which runs the browser, keeps it encrypted.
        </ItemDescription>
        <p role="status" className="text-sm empty:hidden">
          {forget.isError && "That didn't work. Try again."}
          {forget.isSuccess && !browser.has_logins && "Signed out everywhere."}
        </p>
      </ItemContent>
      {browser.has_logins && (
        <ItemActions>
          <Button variant="ghost" size="sm" disabled={forget.isPending} onClick={() => forget.mutate()}>
            {forget.isPending ? "Forgetting…" : "Forget logins"}
          </Button>
        </ItemActions>
      )}
    </Item>
  );
}
