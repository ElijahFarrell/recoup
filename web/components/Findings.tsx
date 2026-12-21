"use client";

import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Item, ItemActions, ItemContent, ItemDescription, ItemGroup, ItemTitle } from "@/components/ui/item";
import { useDecideFinding, useFindings } from "@/hooks/useFindings";
import type { Finding } from "@/lib/api";
import { FindingDecision } from "@/lib/constants";
import { routes } from "@/lib/routes";

// Charges the email scan wants to ask about. A case opens only when you say yes.
export function Findings() {
  const findings = useFindings();
  if (findings.length === 0) return null;
  return (
    <section className="flex flex-col gap-3" aria-label="Found in your email">
      <h2 className="text-sm font-medium text-muted-foreground">Found in your email. Want me to look into it?</h2>
      <ItemGroup>
        {findings.map((finding) => (
          <FindingItem key={finding.id} finding={finding} />
        ))}
      </ItemGroup>
    </section>
  );
}

function FindingItem({ finding }: { finding: Finding }) {
  const router = useRouter();
  const decideFinding = useDecideFinding();
  const decide = (decision: FindingDecision) =>
    decideFinding.mutate(
      { findingId: finding.id, decision },
      { onSuccess: ({ case_id }) => case_id && router.push(routes.case(case_id)) },
    );

  return (
    <Item variant="outline" role="listitem">
      <ItemContent>
        <ItemTitle>{finding.title}</ItemTitle>
        <ItemDescription>{finding.reason}</ItemDescription>
        {decideFinding.isError && (
          <p role="alert" className="text-sm text-destructive">
            That didn&apos;t work. Try again.
          </p>
        )}
      </ItemContent>
      <ItemActions>
        <Button variant="ghost" size="sm" disabled={decideFinding.isPending} onClick={() => decide(FindingDecision.Dismiss)}>
          No thanks
        </Button>
        <Button size="sm" disabled={decideFinding.isPending} onClick={() => decide(FindingDecision.Open)}>
          Look into it
        </Button>
      </ItemActions>
    </Item>
  );
}
