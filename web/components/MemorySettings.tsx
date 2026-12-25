"use client";

import { PlusIcon } from "lucide-react";
import { useState } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { ItemGroup } from "@/components/ui/item";
import { Skeleton } from "@/components/ui/skeleton";
import { useMemory } from "@/hooks/useMemory";
import { useNow } from "@/hooks/useNow";
import { isCurrent } from "@/lib/memory";
import { FactForm } from "./FactForm";
import { FactItem } from "./FactItem";
import { FactProposals } from "./FactProposals";

export function MemorySettings() {
  const { data: facts, isError } = useMemory();
  const now = useNow();
  const [isAdding, setIsAdding] = useState(false);
  const current = facts?.filter(isCurrent) ?? [];
  const ended = facts?.filter((fact) => fact.ended_at) ?? [];

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h2 className="text-lg font-medium">Memory</h2>
          <p className="text-pretty text-muted-foreground">
            What your agents know about you in every case, so you only say it once. They save what you tell them yourself. Anything
            they read somewhere else needs your yes first.
          </p>
        </div>
        <Button variant="outline" size="sm" disabled={isAdding} onClick={() => setIsAdding(true)}>
          <PlusIcon />
          Add
        </Button>
      </div>
      {isError && (
        <Alert variant="destructive">
          <AlertDescription>Couldn&apos;t load what Recoup remembers. Reload the page to try again.</AlertDescription>
        </Alert>
      )}
      {!facts && !isError && <Skeleton className="h-48 w-full" />}
      {isAdding && <FactForm onDone={() => setIsAdding(false)} />}
      <FactProposals />
      {facts?.length === 0 && !isAdding && (
        <p className="text-pretty text-muted-foreground">Nothing yet. Mention your insurer or an account number in a case, or add it here.</p>
      )}
      {current.length > 0 && (
        <ItemGroup className="gap-2">
          {current.map((fact) => (
            <FactItem key={fact.id} fact={fact} now={now} />
          ))}
        </ItemGroup>
      )}
      {ended.length > 0 && (
        <section className="flex flex-col gap-3">
          <h3 className="text-sm font-medium text-muted-foreground">Replaced by something newer</h3>
          <ItemGroup className="gap-2">
            {ended.map((fact) => (
              <FactItem key={fact.id} fact={fact} now={now} />
            ))}
          </ItemGroup>
        </section>
      )}
    </div>
  );
}
