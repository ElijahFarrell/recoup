import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useSaveFact } from "@/hooks/useMemory";
import type { Fact } from "@/lib/api";
import { FACT_KIND_DESCRIPTIONS, FACT_KIND_LABELS, FactKind, MAX_FACT_CHARS } from "@/lib/constants";
import { memoryErrorMessage } from "@/lib/memory";
import { ChoiceGroup } from "./ChoiceGroup";

// Adds a fact, or changes the one given.
export function FactForm({ fact, onDone }: { fact?: Fact; onDone: () => void }) {
  const save = useSaveFact(fact);
  const [text, setText] = useState(fact?.text ?? "");
  const [kind, setKind] = useState<FactKind>(fact && !fact.can_change ? FactKind.StaysTheSame : FactKind.CanChange);

  return (
    <form
      className="flex w-full flex-col gap-3 rounded-lg border p-3"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate({ text, can_change: kind === FactKind.CanChange }, { onSuccess: onDone });
      }}
    >
      <Input
        autoFocus
        aria-label="What to remember"
        placeholder="Your insurer is BlueCross."
        maxLength={MAX_FACT_CHARS}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <div className="flex items-center gap-3 max-sm:flex-col max-sm:items-start">
        <ChoiceGroup label="Can this change?" choices={Object.values(FactKind)} names={FACT_KIND_LABELS} picked={kind} onPick={setKind} />
        <p className="text-pretty text-muted-foreground">{FACT_KIND_DESCRIPTIONS[kind]}</p>
      </div>
      {save.isError && (
        <p role="alert" className="text-destructive">
          {memoryErrorMessage(save.error)}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button variant="ghost" size="sm" onClick={onDone} disabled={save.isPending}>
          Cancel
        </Button>
        <Button type="submit" size="sm" disabled={save.isPending || !text.trim()}>
          {save.isPending ? "Saving…" : "Save"}
        </Button>
      </div>
    </form>
  );
}
