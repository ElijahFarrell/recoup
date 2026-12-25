import Link from "next/link";
import { Item, ItemActions, ItemContent, ItemDescription, ItemGroup, ItemTitle } from "@/components/ui/item";
import type { CaseDigest } from "@/lib/caseDigest";
import { formatMoney, formatTimeAgo } from "@/lib/format";
import { routes } from "@/lib/routes";
import { summarizeEntry } from "@/lib/timeline";
import { NextStep } from "./NextStep";
import { StatusBadge } from "./StatusBadge";

type CaseListProps = { openDigests: CaseDigest[]; finishedDigests: CaseDigest[]; now: number };

export function CaseList({ openDigests, finishedDigests, now }: CaseListProps) {
  return (
    <>
      <CaseSection title="Cases" digests={openDigests} now={now} />
      <CaseSection title="Won and closed" digests={finishedDigests} now={now} />
    </>
  );
}

function CaseSection({ title, digests, now }: { title: string; digests: CaseDigest[]; now: number }) {
  if (digests.length === 0) return null;
  return (
    <section className="flex flex-col gap-3" aria-label={title}>
      <h2 className="text-sm font-medium text-muted-foreground">{title}</h2>
      <ItemGroup className="gap-2">
        {digests.map((digest) => (
          <div key={digest.recoupCase.id} role="listitem">
            <CaseRow digest={digest} now={now} />
          </div>
        ))}
      </ItemGroup>
    </section>
  );
}

function CaseRow({ digest, now }: { digest: CaseDigest; now: number }) {
  const latestEntry = digest.timeline.at(-1);
  return (
    <Item variant="outline" render={<Link href={routes.case(digest.recoupCase.id)} />}>
      <ItemContent className="min-w-0">
        <ItemTitle className="block max-w-full truncate">{digest.recoupCase.title}</ItemTitle>
        {latestEntry && (
          <ItemDescription className="line-clamp-1">
            {formatTimeAgo(latestEntry.at, now)} · {summarizeEntry(latestEntry)}
          </ItemDescription>
        )}
        <span className="text-xs text-muted-foreground">
          {digest.neededFromYou || <NextStep digest={digest} now={now} />}
        </span>
      </ItemContent>
      <ItemActions className="max-sm:basis-full">
        {digest.amountAtStake !== null && <span className="font-medium tabular-nums">{formatMoney(digest.amountAtStake)}</span>}
        <StatusBadge status={digest.agentStatus} />
      </ItemActions>
    </Item>
  );
}
