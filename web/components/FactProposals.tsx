"use client";

import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Item, ItemActions, ItemContent, ItemDescription, ItemGroup, ItemTitle } from "@/components/ui/item";
import { useConfirmFact, useForgetFact, useMemory } from "@/hooks/useMemory";
import type { Fact } from "@/lib/api";
import { isCurrent, isWaitingForYes, memoryErrorMessage } from "@/lib/memory";
import { routes } from "@/lib/routes";

// Facts an agent read somewhere. None of them is used until you say yes. With a case id, only that case's.
export function FactProposals({ caseId }: { caseId?: string }) {
  const { data: facts = [] } = useMemory();
  const proposals = facts.filter((fact) => isWaitingForYes(fact) && (!caseId || fact.case_id === caseId));
  if (proposals.length === 0) return null;
  return (
    <section className="flex flex-col gap-3" aria-label="Waiting to be remembered">
      <h2 className="text-sm font-medium text-muted-foreground">Should Recoup remember this for your other cases?</h2>
      <ItemGroup>
        {proposals.map((fact) => (
          <ProposalItem key={fact.id} fact={fact} replaced={facts.find((other) => other.id === fact.replaces_id && isCurrent(other))} isInCase={caseId !== undefined} />
        ))}
      </ItemGroup>
    </section>
  );
}

function ProposalItem({ fact, replaced, isInCase }: { fact: Fact; replaced?: Fact; isInCase: boolean }) {
  const confirm = useConfirmFact();
  const forget = useForgetFact();
  const isPending = confirm.isPending || forget.isPending;
  const error = confirm.error ?? forget.error;

  return (
    <Item variant="outline" role="listitem">
      <ItemContent>
        <ItemTitle>{fact.text}</ItemTitle>
        <ItemDescription className="line-clamp-none">
          {isInCase || !fact.case_id ? "Your agent read this. You didn't write it yourself." : <>Your agent read this in <Link href={routes.case(fact.case_id)}>one of your cases</Link>.</>}
          {replaced && ` It would take the place of: ${replaced.text}`}
        </ItemDescription>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {memoryErrorMessage(error)}
          </p>
        )}
      </ItemContent>
      <ItemActions>
        <Button variant="ghost" size="sm" disabled={isPending} onClick={() => forget.mutate(fact.id)}>
          No
        </Button>
        <Button size="sm" disabled={isPending} onClick={() => confirm.mutate(fact.id)}>
          Remember
        </Button>
      </ItemActions>
    </Item>
  );
}
