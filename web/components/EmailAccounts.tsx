import { EllipsisIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { useDisconnect, useSetDefaultAccount } from "@/hooks/useConnectors";
import type { Connector } from "@/lib/api";
import { SENDING_CONNECTORS } from "@/lib/constants";

// Each connected address of an email app. New emails go out from the default unless the receipt was in another one.
export function EmailAccounts({ connector: { name, addresses } }: { connector: Connector }) {
  const disconnect = useDisconnect();
  const setDefault = useSetDefaultAccount();
  const hasDefault = SENDING_CONNECTORS.has(name) && addresses.length > 1;

  return (
    <div className="pl-13">
      <ul className="flex flex-col">
        {addresses.map((address, index) => {
          const isDefault = hasDefault && index === 0;
          const isLeaving = disconnect.isPending && disconnect.variables.address === address;
          return (
            <li key={address} className="flex min-h-8 items-center gap-2 text-sm">
              <span className="truncate" title={address}>
                {address}
              </span>
              {isDefault && <span className="shrink-0 text-muted-foreground">Default</span>}
              <DropdownMenu>
                <DropdownMenuTrigger
                  render={
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      className="ml-auto rounded-full text-muted-foreground"
                      aria-label={`Options for ${address}`}
                      disabled={isLeaving || setDefault.isPending}
                    />
                  }
                >
                  <EllipsisIcon />
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-auto">
                  {hasDefault && !isDefault && <DropdownMenuItem onClick={() => setDefault.mutate({ name, address })}>Make default</DropdownMenuItem>}
                  <DropdownMenuItem variant="destructive" onClick={() => disconnect.mutate({ name, address })}>
                    Disconnect
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </li>
          );
        })}
      </ul>
      {(disconnect.isError || setDefault.isError) && (
        <p role="alert" className="text-sm text-destructive">
          That didn&apos;t work. Try again.
        </p>
      )}
    </div>
  );
}
