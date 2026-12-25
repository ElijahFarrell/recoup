import { useMemory } from "@/hooks/useMemory";
import { useNow } from "@/hooks/useNow";
import { formatDate } from "@/lib/format";

// Under a draft: what it took from memory and how fresh that is. Forgotten facts are left out.
export function FactsUsed({ factIds }: { factIds: string[] }) {
  const { data: facts } = useMemory();
  const now = useNow();
  const used = facts?.filter((fact) => factIds.includes(fact.id)) ?? [];
  if (used.length === 0) return null;
  return (
    <div className="border-t bg-muted/30 px-3 py-2 text-muted-foreground">
      <p>Highlighted words come from memory.</p>
      <ul className="mt-1 flex flex-col gap-0.5">
        {used.map((fact) => (
          <li key={fact.id}>
            <span className="text-foreground">{fact.text}</span>{" "}
            {fact.confirmed_at && <>You confirmed this {formatDate(fact.confirmed_at, now)}.</>}
          </li>
        ))}
      </ul>
    </div>
  );
}
