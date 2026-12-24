import { GlobeIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle } from "@/components/ui/item";
import { useAgentBrowser, useForgetBrowserLogins } from "@/hooks/useAgentBrowser";

export function BrowserLogins() {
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
