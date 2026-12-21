import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle } from "@/components/ui/item";
import { Spinner } from "@/components/ui/spinner";
import { useConnectStep } from "@/hooks/useConnectStep";
import type { PendingStep } from "@/lib/caseDigest";
import { CONNECTOR_LABELS, type ConnectorName } from "@/lib/constants";
import { CONNECTOR_ICONS } from "@/lib/connectorIcons";
import { routes } from "@/lib/routes";

type ConnectCardProps = { step: PendingStep; connector: ConnectorName; caseTitle?: string };

// The agent needs an account it can't read yet. Connect opens the provider's sign-in, which
// comes back to this case, and the agent carries on from there.
export function ConnectCard({ step, connector, caseTitle }: ConnectCardProps) {
  const { connect, decline, isConnected, isOpening, isSaving, isError } = useConnectStep(step, connector);
  const Icon = CONNECTOR_ICONS[connector];

  return (
    <Item variant="outline">
      <ItemMedia variant="icon">
        <Icon />
      </ItemMedia>
      <ItemContent>
        <ItemTitle>{isConnected ? `${CONNECTOR_LABELS[connector].name} is connected` : step.title}</ItemTitle>
        {caseTitle && (
          <Link href={routes.case(step.caseId)} className="w-fit text-sm text-muted-foreground underline-offset-4 hover:underline">
            {caseTitle}
          </Link>
        )}
        <ItemDescription className="line-clamp-none">{step.instructions}</ItemDescription>
        <p className="text-xs text-muted-foreground">{CONNECTOR_LABELS[connector].use} You can disconnect it anytime.</p>
        {isError && (
          <p role="alert" className="text-sm text-destructive">
            That didn&apos;t work. Try again.
          </p>
        )}
      </ItemContent>
      <ItemActions>
        {isConnected && !isError ? (
          <Spinner aria-label="Telling your agent" />
        ) : (
          <>
            <Button variant="ghost" size="sm" disabled={isOpening || isSaving} onClick={decline}>
              Not now
            </Button>
            <Button size="sm" disabled={isOpening || isSaving} onClick={connect}>
              {isOpening ? "Opening…" : "Connect"}
            </Button>
          </>
        )}
      </ItemActions>
    </Item>
  );
}
