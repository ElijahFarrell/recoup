"use client";

import { ChevronLeftIcon, ChevronRightIcon } from "lucide-react";
import { useState } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Item, ItemActions, ItemContent, ItemDescription, ItemGroup, ItemTitle } from "@/components/ui/item";
import { Skeleton } from "@/components/ui/skeleton";
import { usePlaybooks } from "@/hooks/usePlaybooks";
import type { Playbook } from "@/lib/api";
import type { CaseType } from "@/lib/constants";
import { PlaybookInstructions } from "./PlaybookInstructions";

export function PlaybookSettings() {
  const { data: playbooks, isError } = usePlaybooks();
  const [openType, setOpenType] = useState<CaseType | null>(null);
  const openPlaybook = playbooks?.find((playbook) => playbook.case_type === openType);

  if (openPlaybook) return <PlaybookDetail playbook={openPlaybook} onBack={() => setOpenType(null)} />;
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h2 className="text-lg font-medium">Playbooks</h2>
        <p className="text-pretty text-muted-foreground">What your agents know about each kind of problem. A new case gets the one that fits.</p>
      </div>
      {isError && (
        <Alert variant="destructive">
          <AlertDescription>Couldn&apos;t load the playbooks. Reload the page to try again.</AlertDescription>
        </Alert>
      )}
      {!playbooks && !isError && <Skeleton className="h-48 w-full" />}
      <ItemGroup className="gap-2">
        {playbooks?.map((playbook) => (
          <Item key={playbook.case_type} variant="outline" render={<button type="button" onClick={() => setOpenType(playbook.case_type)} />}>
            <ItemContent className="text-left">
              <ItemTitle>{playbook.title}</ItemTitle>
              <ItemDescription>{playbook.description}</ItemDescription>
            </ItemContent>
            <ItemActions>
              <ChevronRightIcon className="size-4 text-muted-foreground" />
            </ItemActions>
          </Item>
        ))}
      </ItemGroup>
    </div>
  );
}

function PlaybookDetail({ playbook, onBack }: { playbook: Playbook; onBack: () => void }) {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col items-start gap-1">
        <Button variant="ghost" size="sm" className="mb-2 -ml-2 text-muted-foreground" onClick={onBack}>
          <ChevronLeftIcon />
          Playbooks
        </Button>
        <h2 className="text-lg font-medium">{playbook.title}</h2>
        <p className="text-pretty text-muted-foreground">{playbook.description}</p>
      </div>
      <PlaybookInstructions instructions={playbook.instructions} />
    </div>
  );
}
