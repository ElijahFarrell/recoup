"use client";

import { ChevronRightIcon, SearchIcon } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { ItemGroup } from "@/components/ui/item";
import { Skeleton } from "@/components/ui/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { useConnectorCatalog } from "@/hooks/useConnectorCatalog";
import type { Connector } from "@/lib/api";
import { CONNECTOR_CATEGORY_LABELS, ConnectorCategory, ConnectorFilter } from "@/lib/constants";
import { BrowserLogins } from "./BrowserLogins";
import { ConnectorLogo } from "./ConnectorLogo";
import { ConnectorTile } from "./ConnectorTile";
import { ScanEmail } from "./ScanEmail";

const FILTER_CHIPS = [
  { filter: ConnectorFilter.All, label: "All" },
  ...Object.values(ConnectorCategory).map((category) => ({ filter: category, label: CONNECTOR_CATEGORY_LABELS[category] })),
];

// The apps your agents can use. Shown in a pop-up, and on its own page after a sign-in.
export function ConnectorCatalog({ heading }: { heading: React.ReactNode }) {
  const catalog = useConnectorCatalog();
  const isShowingConnected = catalog.filter === ConnectorFilter.Connected;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
        <div className="flex min-h-8 items-center justify-between gap-4">
          {heading}
          {catalog.connected.length > 0 && (
            <ConnectedButton
              connected={catalog.connected}
              isPressed={isShowingConnected}
              onClick={() => catalog.pickFilter(isShowingConnected ? ConnectorFilter.All : ConnectorFilter.Connected)}
            />
          )}
        </div>
        <InputGroup className="h-10">
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput
            type="search"
            aria-label="Search apps"
            placeholder="Search apps"
            value={catalog.searchText}
            onChange={(event) => catalog.search(event.target.value)}
          />
        </InputGroup>
        <ToggleGroup
          aria-label="Kind of app"
          className="flex-wrap"
          value={[catalog.filter]}
          // Pressing the chip that's already on leaves nothing picked, which means all of them.
          onValueChange={([picked]) => catalog.pickFilter((picked as ConnectorFilter | undefined) ?? ConnectorFilter.All)}
        >
          {FILTER_CHIPS.map(({ filter, label }) => (
            <ToggleGroupItem
              key={filter}
              value={filter}
              className="rounded-full bg-muted px-3 aria-pressed:bg-primary aria-pressed:text-primary-foreground aria-pressed:hover:bg-primary/90 aria-pressed:hover:text-primary-foreground"
            >
              {label}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
        <p className="text-sm text-pretty text-muted-foreground">
          Your agents only read from these. An email goes out after you approve it, or by itself in a case you gave full access.
        </p>
      </div>

      {catalog.isError && (
        <Alert variant="destructive">
          <AlertDescription>Couldn&apos;t check your accounts. Reload the page to try again.</AlertDescription>
        </Alert>
      )}
      {catalog.isAvailable === false && (
        <Alert>
          <AlertDescription>This server has no COMPOSIO_API_KEY, so there is nothing to connect yet.</AlertDescription>
        </Alert>
      )}

      {catalog.isLoading && <Skeleton className="h-48 w-full" />}
      {catalog.sections.map(({ category, connectors }) => (
        <CatalogSection key={category} title={CONNECTOR_CATEGORY_LABELS[category]}>
          {connectors.map((connector) => (
            <ConnectorTile
              key={connector.name}
              connector={connector}
              canConnect={catalog.isAvailable === true}
              canDisconnect={isShowingConnected}
            />
          ))}
        </CatalogSection>
      ))}
      {!catalog.isLoading && !catalog.isError && catalog.sections.length === 0 && (
        <p role="status" className="py-8 text-center text-sm text-muted-foreground">
          {isShowingConnected ? "Nothing is connected." : `No app matches “${catalog.searchText.trim()}”.`}
        </p>
      )}

      {catalog.isShowingEverything && (
        <div className="flex flex-col gap-3">
          {catalog.hasGmail && <ScanEmail />}
          <BrowserLogins />
        </div>
      )}
    </div>
  );
}

type ConnectedButtonProps = { connected: Connector[]; isPressed: boolean; onClick: () => void };

// Shows only what's connected, which is also where you disconnect.
function ConnectedButton({ connected, isPressed, onClick }: ConnectedButtonProps) {
  return (
    <Button variant="ghost" size="sm" aria-pressed={isPressed} className="text-muted-foreground aria-pressed:bg-muted" onClick={onClick}>
      <span className="flex -space-x-1.5">
        {connected.map(({ name }) => (
          <ConnectorLogo key={name} name={name} className="size-5 rounded-md p-0.5" />
        ))}
      </span>
      {connected.length} connected
      <ChevronRightIcon />
    </Button>
  );
}

function CatalogSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-1">
      <h3 className="text-sm font-medium">{title}</h3>
      <ItemGroup className="grid gap-x-6 gap-y-1 sm:grid-cols-2">{children}</ItemGroup>
    </section>
  );
}
