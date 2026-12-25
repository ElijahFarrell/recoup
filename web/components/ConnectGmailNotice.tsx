import { Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle } from "@/components/ui/item";
import { useConnectors } from "@/hooks/useConnectors";
import { ConnectorName } from "@/lib/constants";
import { ConnectGmailButton } from "./ConnectGmailButton";
import { ConnectorLogo } from "./ConnectorLogo";

// For someone with an open case and no Gmail: the case will get stuck at its first email.
export function ConnectGmailNotice() {
  const { isAvailable, hasGmail } = useConnectors();
  if (!isAvailable || hasGmail) return null;
  return (
    <Item variant="muted">
      <ItemMedia>
        <ConnectorLogo name={ConnectorName.Gmail} />
      </ItemMedia>
      <ItemContent>
        <ItemTitle>Your cases can&apos;t send email yet</ItemTitle>
        <ItemDescription>Connect Gmail so Recoup can send what you approve and see the answers.</ItemDescription>
      </ItemContent>
      <ItemActions>
        <ConnectGmailButton />
      </ItemActions>
    </Item>
  );
}
