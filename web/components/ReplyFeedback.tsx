"use client";

import { ThumbsDownIcon, ThumbsUpIcon } from "lucide-react";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { useReplyFeedback } from "@/hooks/useFeedback";
import { Rating, RATING_LABELS } from "@/lib/constants";
import { FeedbackForm } from "./FeedbackForm";

const RATING_ICONS = { [Rating.Up]: ThumbsUpIcon, [Rating.Down]: ThumbsDownIcon };

export function ReplyFeedback({ caseId, eventSeq }: { caseId: string; eventSeq: number }) {
  const { feedback, isFormOpen, closeForm, pickRating, sendDetails, isSaving, isError } = useReplyFeedback(caseId, eventSeq);

  return (
    <div className="flex flex-col gap-2">
      <ToggleGroup
        aria-label="Rate this answer"
        size="sm"
        spacing={0.5}
        className="-ml-1.5"
        disabled={isSaving}
        value={feedback ? [feedback.rating] : []}
        onValueChange={([rating]) => pickRating(rating as Rating | undefined)}
      >
        {Object.values(Rating).map((rating) => {
          const Icon = RATING_ICONS[rating];
          return (
            <ToggleGroupItem key={rating} value={rating} aria-label={RATING_LABELS[rating].name} className="px-1.5 text-muted-foreground aria-pressed:text-foreground">
              <Icon />
            </ToggleGroupItem>
          );
        })}
      </ToggleGroup>
      {isFormOpen && feedback && <FeedbackForm feedback={feedback} isSaving={isSaving} onSend={sendDetails} onClose={closeForm} />}
      {isError && (
        <p role="alert" className="text-sm text-destructive">
          That didn&apos;t save. Try again.
        </p>
      )}
    </div>
  );
}
