"use client";

import { ChevronRightIcon } from "lucide-react";
import { useState } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Item, ItemActions, ItemContent, ItemDescription, ItemGroup, ItemTitle } from "@/components/ui/item";
import { Skeleton } from "@/components/ui/skeleton";
import { usePlaybooks } from "@/hooks/usePlaybooks";
import type { CaseType } from "@/lib/constants";
import { PlaybookDetail } from "./PlaybookDetail";

export function PlaybookSettings() {
  const { data: playbooks, isError } = usePlaybooks();
  const [openType, setOpenType] = useState<CaseType | null>(null);
  const openPlaybook = playbooks?.find((playbook) => playbook.case_type === openType);

  if (openPlaybook) return <PlaybookDetail playbook={openPlaybook} onBack={() => setOpenType(null)} />;
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h2 className="text-lg font-medium">Playbooks</h2>
        <p className="text-pretty text-muted-foreground">What your agents know about each kind of problem. A new case gets the one that fits. Change any of them to work your way.</p>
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
              {playbook.is_edited && <Badge variant="secondary">Edited</Badge>}
              <ChevronRightIcon className="size-4 text-muted-foreground" />
            </ItemActions>
          </Item>
        ))}
      </ItemGroup>
    </div>
  );
}
