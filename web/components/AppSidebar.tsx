"use client";

import { InboxIcon, SquarePenIcon } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar";
import { Kbd } from "@/components/ui/kbd";
import { useCaseAgents } from "@/hooks/useCaseAgents";
import { useHotkeys } from "@/hooks/useHotkeys";
import type { CaseDigest } from "@/lib/caseDigest";
import { AGENT_STATUS_LABELS, Hotkey } from "@/lib/constants";
import { routes } from "@/lib/routes";
import { StatusDot } from "./StatusDot";
import { ThemeToggle } from "./ThemeToggle";

// Every case has its own agent, and this is the whole navigation: what needs you, then the cases.
export function AppSidebar() {
  const router = useRouter();
  const pathname = usePathname();
  const { setOpenMobile } = useSidebar();
  const { openDigests, finishedDigests, pendingApprovals } = useCaseAgents();
  useHotkeys({ [Hotkey.NewCase]: () => router.push(routes.newCase) });

  // On a phone the sidebar covers the page, so following a link closes it.
  const closeOnMobile = () => setOpenMobile(false);

  return (
    <Sidebar>
      <SidebarHeader>
        <Link href={routes.home} onClick={closeOnMobile} className="px-2 pt-2 pb-1 text-base font-semibold tracking-tight">
          Chase
        </Link>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton isActive={pathname === routes.newCase} render={<Link href={routes.newCase} onClick={closeOnMobile} />}>
              <SquarePenIcon />
              New case
              <Kbd className="ml-auto uppercase max-md:hidden">{Hotkey.NewCase}</Kbd>
            </SidebarMenuButton>
          </SidebarMenuItem>
          <SidebarMenuItem>
            <SidebarMenuButton isActive={pathname === routes.home} render={<Link href={routes.home} onClick={closeOnMobile} />}>
              <InboxIcon />
              Waiting on you
            </SidebarMenuButton>
            {pendingApprovals.length > 0 && <SidebarMenuBadge>{pendingApprovals.length}</SidebarMenuBadge>}
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <CaseGroup label="Cases" digests={openDigests} pathname={pathname} onNavigate={closeOnMobile} />
        <CaseGroup label="Won and closed" digests={finishedDigests} pathname={pathname} onNavigate={closeOnMobile} />
      </SidebarContent>
      <SidebarFooter className="items-start">
        <ThemeToggle />
      </SidebarFooter>
    </Sidebar>
  );
}

type CaseGroupProps = { label: string; digests: CaseDigest[]; pathname: string; onNavigate: () => void };

function CaseGroup({ label, digests, pathname, onNavigate }: CaseGroupProps) {
  if (digests.length === 0) return null;
  return (
    <SidebarGroup>
      <SidebarGroupLabel>{label}</SidebarGroupLabel>
      <SidebarGroupContent>
        <SidebarMenu>
          {digests.map(({ chaseCase, agentStatus }) => (
            <SidebarMenuItem key={chaseCase.id}>
              <SidebarMenuButton
                isActive={pathname === routes.case(chaseCase.id)}
                title={`${chaseCase.title} (${AGENT_STATUS_LABELS[agentStatus]})`}
                render={<Link href={routes.case(chaseCase.id)} onClick={onNavigate} />}
              >
                <StatusDot status={agentStatus} />
                <span>{chaseCase.title}</span>
              </SidebarMenuButton>
            </SidebarMenuItem>
          ))}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  );
}
