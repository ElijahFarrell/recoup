"use client";

import Link from "next/link";
import { Button, buttonVariants } from "@/components/ui/button";
import { useAccount, useDeleteAccount, useSignOut } from "@/hooks/useAccount";
import { useAllowance } from "@/hooks/useAllowance";
import { useNewCaseMode } from "@/hooks/useNewCaseMode";
import { useSlack } from "@/hooks/useSlack";
import { useTheme } from "@/hooks/useTheme";
import { AGENT_MODE_LABELS, AgentMode, Theme, THEME_LABELS } from "@/lib/constants";
import { formatRenewalDate } from "@/lib/format";
import { routes } from "@/lib/routes";
import { AccountAvatar } from "./AccountAvatar";
import { AllowanceMeter } from "./AllowanceMeter";
import { ChoiceGroup } from "./ChoiceGroup";
import { ConfirmDeleteButton } from "./ConfirmDeleteButton";
import { SlackButton } from "./SlackButton";

// Full access is left out: you give it to one case at a time.
const DEFAULT_MODES = [AgentMode.Ask, AgentMode.Auto];

export function GeneralSettings() {
  const { account } = useAccount();
  const allowance = useAllowance();
  const slack = useSlack();
  const signOut = useSignOut();
  const deleteAccount = useDeleteAccount();
  const [theme, pickTheme] = useTheme();
  const [mode, pickMode] = useNewCaseMode();

  return (
    <div className="flex flex-col gap-6">
      <h2 className="text-lg font-medium">General</h2>
      <div className="divide-y">
        {account?.can_sign_out && (
          <div className="flex items-center gap-3 pb-5">
            <AccountAvatar account={account} size="lg" />
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">{account.name || account.email}</p>
              <p className="truncate text-muted-foreground">{account.email}</p>
            </div>
            <Button variant="outline" size="sm" disabled={signOut.isPending} onClick={() => signOut.mutate()}>
              Sign out
            </Button>
          </div>
        )}
        {allowance && allowance.used_percent !== null && (
          <SettingRow
            title="Free allowance"
            description={`Renews ${formatRenewalDate(allowance.renews_at)}. If it runs out, your cases pause until then. Nothing is lost.`}
          >
            <AllowanceMeter usedPercent={allowance.used_percent} />
          </SettingRow>
        )}
        <SettingRow title="Appearance">
          <ChoiceGroup label="Appearance" choices={Object.values(Theme)} names={THEME_LABELS} picked={theme} onPick={pickTheme} />
        </SettingRow>
        <SettingRow title="New cases start in" description={`${AGENT_MODE_LABELS[mode].description} You can change it per case, and full access is only ever given to one case at a time.`}>
          <ChoiceGroup label="New cases start in" choices={DEFAULT_MODES} names={MODE_NAMES} picked={mode} onPick={pickMode} />
        </SettingRow>
        {slack?.available && (
          <SettingRow
            title="Slack"
            description={
              slack.connected
                ? "Message Recoup there to open a case. It writes when it needs you and when a case ends."
                : "Open cases and approve emails from your direct messages with Recoup."
            }
          >
            <SlackButton isConnected={slack.connected} />
          </SettingRow>
        )}
        {account?.reads_reports && (
          <SettingRow title="Feedback" description="What people thought of their agents' answers. Only you can see this.">
            <Link href={routes.reports} className={buttonVariants({ variant: "outline", size: "sm" })}>
              Open
            </Link>
          </SettingRow>
        )}
        <SettingRow title="Privacy" description="What Recoup keeps, who else handles it, and how to have it deleted.">
          <Link href={routes.privacy} className={buttonVariants({ variant: "outline", size: "sm" })}>
            Read
          </Link>
        </SettingRow>
        {account?.can_sign_out && (
          <SettingRow title="Delete account" description="Removes your cases, files, saved facts and connected accounts.">
            <ConfirmDeleteButton
              label="Delete account"
              question="Delete your account?"
              isPending={deleteAccount.isPending}
              isError={deleteAccount.isError}
              onConfirm={() => deleteAccount.mutate()}
            >
              All your cases, files and saved facts are deleted for good, your agents stop, and your connected accounts are disconnected. Emails already sent
              stay in your email account, and messages in Slack stay there.
            </ConfirmDeleteButton>
          </SettingRow>
        )}
      </div>
    </div>
  );
}

const MODE_NAMES: Record<AgentMode, string> = {
  [AgentMode.Ask]: AGENT_MODE_LABELS[AgentMode.Ask].name,
  [AgentMode.Auto]: AGENT_MODE_LABELS[AgentMode.Auto].name,
  [AgentMode.FullAccess]: AGENT_MODE_LABELS[AgentMode.FullAccess].name,
};

type SettingRowProps = { title: string; description?: string; children: React.ReactNode };

function SettingRow({ title, description, children }: SettingRowProps) {
  return (
    <div className="flex items-center justify-between gap-6 py-5 max-sm:flex-col max-sm:items-start max-sm:gap-3">
      <div className="flex flex-col gap-0.5">
        <h3 className="font-medium">{title}</h3>
        {description && <p className="text-pretty text-muted-foreground">{description}</p>}
      </div>
      {children}
    </div>
  );
}
