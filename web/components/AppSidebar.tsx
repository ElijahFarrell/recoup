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
import { useReplyCheck } from "@/hooks/useReplyCheck";
import type { CaseDigest } from "@/lib/caseDigest";
import { AGENT_STATUS_LABELS, Hotkey } from "@/lib/constants";
import { routes } from "@/lib/routes";
import { AccountButton } from "./AccountButton";
import { StatusDot } from "./StatusDot";

// Every case has its own agent, and this is the whole navigation: what needs you, then the cases.
export function AppSidebar() {
  const router = useRouter();
  const pathname = usePathname();
  const { setOpenMobile } = useSidebar();
  const { openDigests, finishedDigests, pendingApprovals, pendingSteps } = useCaseAgents();
  useReplyCheck({ hasOpenCases: openDigests.length > 0 });
  useHotkeys({ [Hotkey.NewCase]: () => router.push(routes.newCase) });

  const waitingCount = pendingApprovals.length + pendingSteps.length;

  // On a phone the sidebar covers the page, so following a link closes it.
  const closeOnMobile = () => setOpenMobile(false);

  return (
    <Sidebar variant="inset">
      <SidebarHeader>
        <Link href={routes.home} onClick={closeOnMobile} className="px-2 pt-2 pb-1 text-base font-semibold tracking-tight">
          Recoup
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
            {waitingCount > 0 && <SidebarMenuBadge>{waitingCount}</SidebarMenuBadge>}
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <CaseGroup label="Cases" digests={openDigests} pathname={pathname} onNavigate={closeOnMobile} />
        <CaseGroup label="Won and closed" digests={finishedDigests} pathname={pathname} onNavigate={closeOnMobile} />
      </SidebarContent>
      <SidebarFooter>
        <AccountButton onNavigate={closeOnMobile} />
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
          {digests.map(({ recoupCase, agentStatus }) => (
            <SidebarMenuItem key={recoupCase.id}>
              <SidebarMenuButton
                isActive={pathname === routes.case(recoupCase.id)}
                title={`${recoupCase.title} (${AGENT_STATUS_LABELS[agentStatus]})`}
                render={<Link href={routes.case(recoupCase.id)} onClick={onNavigate} />}
              >
                <StatusDot status={agentStatus} />
                <span>{recoupCase.title}</span>
              </SidebarMenuButton>
            </SidebarMenuItem>
          ))}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  );
}
