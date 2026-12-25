import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useSavePlaybook } from "@/hooks/usePlaybooks";
import type { Playbook } from "@/lib/api";
import { MAX_PLAYBOOK_CHARS } from "@/lib/constants";

type PlaybookEditorProps = { playbook: Playbook; draft: string; onChange: (draft: string) => void; onDone: () => void };

export function PlaybookEditor({ playbook, draft, onChange, onDone }: PlaybookEditorProps) {
  const save = useSavePlaybook(playbook.case_type);
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate(draft, { onSuccess: onDone });
      }}
    >
      <Textarea
        aria-label={`Instructions for ${playbook.title}`}
        className="h-96 field-sizing-fixed leading-relaxed"
        maxLength={MAX_PLAYBOOK_CHARS}
        value={draft}
        onChange={(event) => onChange(event.target.value)}
      />
      {save.isError && (
        <Alert variant="destructive">
          <AlertDescription>That didn&apos;t save. Try again.</AlertDescription>
        </Alert>
      )}
      <div className="flex items-center justify-between gap-4">
        <p className="text-pretty text-muted-foreground">
          Used by cases you open from now on. Whatever it says, your agents still follow the mode you gave them.
        </p>
        <div className="flex shrink-0 gap-2">
          <Button variant="ghost" size="sm" onClick={onDone} disabled={save.isPending}>
            Cancel
          </Button>
          <Button type="submit" size="sm" disabled={save.isPending || !draft.trim() || draft === playbook.instructions}>
            {save.isPending ? "Saving…" : "Save"}
          </Button>
        </div>
      </div>
    </form>
  );
}
