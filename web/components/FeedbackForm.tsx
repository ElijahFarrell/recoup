import { useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { Feedback, FeedbackFields } from "@/lib/api";
import { MAX_FEEDBACK_NOTE_CHARS, RATING_LABELS } from "@/lib/constants";

type FeedbackFormProps = {
  feedback: Feedback;
  isSaving: boolean;
  onSend: (details: Pick<FeedbackFields, "note" | "share_case">) => void;
  onClose: () => void;
};

// The thumb is already saved. This adds a note, and the case if you want to share it.
export function FeedbackForm({ feedback, isSaving, onSend, onClose }: FeedbackFormProps) {
  const [note, setNote] = useState(feedback.note);
  const [sharesCase, setSharesCase] = useState(feedback.share_case);
  const shareId = useId();
  const { question } = RATING_LABELS[feedback.rating];

  return (
    <form
      className="flex max-w-lg flex-col gap-3 rounded-lg border p-3"
      onSubmit={(event) => {
        event.preventDefault();
        onSend({ note, share_case: sharesCase });
      }}
    >
      <Textarea
        autoFocus
        aria-label={question}
        placeholder={question}
        maxLength={MAX_FEEDBACK_NOTE_CHARS}
        value={note}
        onChange={(event) => setNote(event.target.value)}
      />
      <div className="flex items-start gap-2">
        <Checkbox id={shareId} checked={sharesCase} onCheckedChange={setSharesCase} />
        <div className="flex flex-col gap-1">
          <Label htmlFor={shareId}>Share a copy of this case, up to here</Label>
          <p className="text-xs text-pretty text-muted-foreground">
            Helps make Recoup better. It has your messages and emails in it, but not your files. The person who runs Recoup reads your note either way.
          </p>
        </div>
      </div>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" size="sm" onClick={onClose}>
          Skip
        </Button>
        <Button type="submit" size="sm" disabled={isSaving}>
          Send
        </Button>
      </div>
    </form>
  );
}
