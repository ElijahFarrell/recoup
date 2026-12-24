"use client";

import { ChevronsUpDownIcon, LogOutIcon } from "lucide-react";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { SidebarMenu, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar";
import { useAccount, useSignOut } from "@/hooks/useAccount";

// Without a login (your own machine) there is nobody to show and nothing to sign out of.
export function AccountMenu() {
  const { account } = useAccount();
  const signOut = useSignOut();
  if (!account?.can_sign_out) return null;
  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger render={<SidebarMenuButton title={account.email} />}>
            <span className="truncate">{account.name || account.email}</span>
            <ChevronsUpDownIcon className="ml-auto" />
          </DropdownMenuTrigger>
          <DropdownMenuContent side="top">
            <DropdownMenuItem disabled={signOut.isPending} onClick={() => signOut.mutate()}>
              <LogOutIcon />
              Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  );
}
