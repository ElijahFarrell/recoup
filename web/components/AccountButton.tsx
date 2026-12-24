"use client";

import { SettingsIcon } from "lucide-react";
import Link from "next/link";
import { SidebarMenu, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar";
import { useAccount } from "@/hooks/useAccount";
import { SettingsSection } from "@/lib/constants";
import { routes } from "@/lib/routes";
import { AccountAvatar } from "./AccountAvatar";

// Your name, which opens Settings. Without a login (your own machine) there's no name to show.
export function AccountButton({ onNavigate }: { onNavigate: () => void }) {
  const { account } = useAccount();
  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <SidebarMenuButton
          size={account?.can_sign_out ? "lg" : "default"}
          render={<Link href={routes.settings(SettingsSection.General)} onClick={onNavigate} />}
        >
          {account?.can_sign_out ? (
            <>
              <AccountAvatar account={account} />
              <span className="flex-1 truncate font-medium">{account.name || account.email}</span>
              <SettingsIcon className="text-muted-foreground" aria-label="Settings" />
            </>
          ) : (
            <>
              <SettingsIcon />
              Settings
            </>
          )}
        </SidebarMenuButton>
      </SidebarMenuItem>
    </SidebarMenu>
  );
}
