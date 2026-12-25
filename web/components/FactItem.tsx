import { PencilIcon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Item, ItemActions, ItemContent, ItemDescription, ItemTitle } from "@/components/ui/item";
import { useConfirmFact } from "@/hooks/useMemory";
import type { Fact } from "@/lib/api";
import { FactSource } from "@/lib/constants";
import { formatDate } from "@/lib/format";
import { memoryErrorMessage } from "@/lib/memory";
import { routes } from "@/lib/routes";
import { FactForm } from "./FactForm";
import { ForgetFactButton } from "./ForgetFactButton";

export function FactItem({ fact, now }: { fact: Fact; now: number }) {
  const [isEditing, setIsEditing] = useState(false);
  const confirm = useConfirmFact();

  if (isEditing) return <FactForm fact={fact} onDone={() => setIsEditing(false)} />;
  return (
    <Item variant="outline" role="listitem">
      <ItemContent>
        <ItemTitle>{fact.text}</ItemTitle>
        <ItemDescription className="line-clamp-4">
          <WhereFrom fact={fact} /> {standingOf(fact, now)}
        </ItemDescription>
        {fact.needs_confirming && <p>It&apos;s been a while. Your agents will ask before they use it.</p>}
        {confirm.isError && (
          <p role="alert" className="text-destructive">
            {memoryErrorMessage(confirm.error)}
          </p>
        )}
      </ItemContent>
      <ItemActions>
        {fact.needs_confirming && (
          <Button size="sm" disabled={confirm.isPending} onClick={() => confirm.mutate(fact.id)}>
            Still right
          </Button>
        )}
        {!fact.ended_at && (
          <Button variant="ghost" size="icon-sm" aria-label={`Edit: ${fact.text}`} onClick={() => setIsEditing(true)}>
            <PencilIcon />
          </Button>
        )}
        <ForgetFactButton fact={fact} />
      </ItemActions>
    </Item>
  );
}

function standingOf(fact: Fact, now: number): string {
  if (fact.ended_at) {
    const endedOn = formatDate(fact.ended_at, now);
    // One that never changes was only replaced because it was wrong. Agents aren't told those.
    return fact.can_change ? `True until about ${endedOn}, so it's still used for older bills.` : `Corrected ${endedOn}, so it's no longer used.`;
  }
  return fact.confirmed_at ? `Confirmed ${formatDate(fact.confirmed_at, now)}.` : "";
}

function WhereFrom({ fact }: { fact: Fact }) {
  if (fact.source === FactSource.Settings) return "You added this here.";
  if (!fact.case_id) return "This came from a case you deleted.";
  const caseLink = <Link href={routes.case(fact.case_id)}>a case</Link>;
  if (fact.source === FactSource.Outside) return <>Your agent read this in {caseLink}, and you said yes.</>;
  return (
    <>
      You wrote “{fact.quote}” in {caseLink}.
    </>
  );
}
