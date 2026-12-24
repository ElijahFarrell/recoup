"use client";

import { Button } from "@/components/ui/button";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { useAccount, useSignOut } from "@/hooks/useAccount";
import { useNewCaseMode } from "@/hooks/useNewCaseMode";
import { useTheme } from "@/hooks/useTheme";
import { AGENT_MODE_LABELS, AgentMode, Theme, THEME_LABELS } from "@/lib/constants";
import { AccountAvatar } from "./AccountAvatar";

// Full access is left out: you give it to one case at a time.
const DEFAULT_MODES = [AgentMode.Ask, AgentMode.Auto];

export function GeneralSettings() {
  const { account } = useAccount();
  const signOut = useSignOut();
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
        <SettingRow title="Appearance">
          <ChoiceGroup label="Appearance" choices={Object.values(Theme)} names={THEME_LABELS} picked={theme} onPick={pickTheme} />
        </SettingRow>
        <SettingRow title="New cases start in" description={AGENT_MODE_LABELS[mode].description}>
          <ChoiceGroup label="New cases start in" choices={DEFAULT_MODES} names={MODE_NAMES} picked={mode} onPick={pickMode} />
        </SettingRow>
      </div>
      <p className="text-muted-foreground">You can change the mode of any case while it runs. Full access is only ever given to one case at a time.</p>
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

type ChoiceGroupProps<Choice extends string> = {
  label: string;
  choices: Choice[];
  names: Record<Choice, string>;
  picked: Choice;
  onPick: (choice: Choice) => void;
};

function ChoiceGroup<Choice extends string>({ label, choices, names, picked, onPick }: ChoiceGroupProps<Choice>) {
  return (
    <ToggleGroup
      aria-label={label}
      variant="outline"
      size="sm"
      spacing={0}
      className="shrink-0"
      value={[picked]}
      // Pressing the choice that's already on leaves nothing picked, which changes nothing.
      onValueChange={([choice]) => choice && onPick(choice as Choice)}
    >
      {choices.map((choice) => (
        <ToggleGroupItem key={choice} value={choice} className="px-3">
          {names[choice]}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}
