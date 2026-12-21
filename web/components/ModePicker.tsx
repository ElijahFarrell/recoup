"use client";

import { ChevronDownIcon, HandIcon, type LucideIcon, SparklesIcon, TriangleAlertIcon } from "lucide-react";
import { useState } from "react";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { InputGroupButton } from "@/components/ui/input-group";
import { AGENT_MODE_LABELS, AgentMode } from "@/lib/constants";
import { cn } from "@/lib/utils";

const MODE_ICONS: Record<AgentMode, LucideIcon> = {
  [AgentMode.Ask]: HandIcon,
  [AgentMode.Auto]: SparklesIcon,
  [AgentMode.FullAccess]: TriangleAlertIcon,
};

type ModePickerProps = { mode: AgentMode; onPick: (mode: AgentMode) => void; isPending?: boolean };

// What the agent may do without asking. Full access asks you to confirm first.
export function ModePicker({ mode, onPick, isPending = false }: ModePickerProps) {
  const [isConfirming, setIsConfirming] = useState(false);
  const Icon = MODE_ICONS[mode];

  const pick = (nextMode: AgentMode) => {
    if (nextMode === mode) return;
    if (nextMode === AgentMode.FullAccess) setIsConfirming(true);
    else onPick(nextMode);
  };

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger
          render={
            <InputGroupButton
              size="sm"
              aria-label={`Mode: ${AGENT_MODE_LABELS[mode].name}`}
              aria-busy={isPending}
              className={cn(mode === AgentMode.FullAccess && "text-destructive hover:text-destructive")}
            />
          }
        >
          <Icon />
          {AGENT_MODE_LABELS[mode].name}
          <ChevronDownIcon />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-72">
          <DropdownMenuRadioGroup value={mode} onValueChange={(value) => pick(value as AgentMode)}>
            {Object.values(AgentMode).map((option) => (
              <DropdownMenuRadioItem key={option} value={option} closeOnClick>
                <span className="flex flex-col">
                  <span className="font-medium">{AGENT_MODE_LABELS[option].name}</span>
                  <span className="text-muted-foreground">{AGENT_MODE_LABELS[option].description}</span>
                </span>
              </DropdownMenuRadioItem>
            ))}
          </DropdownMenuRadioGroup>
        </DropdownMenuContent>
      </DropdownMenu>

      <AlertDialog open={isConfirming} onOpenChange={setIsConfirming}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Let it act without asking?</AlertDialogTitle>
            <AlertDialogDescription>
              On this case, emails go out from your Gmail the moment the agent writes them, and on websites it presses buttons that
              cancel, submit or buy. That includes when a follow-up fires while you&apos;re away, and you can&apos;t take it back. It can
              get facts wrong, and an email or a page it reads could try to trick it.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() => {
                setIsConfirming(false);
                onPick(AgentMode.FullAccess);
              }}
            >
              Give full access
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
