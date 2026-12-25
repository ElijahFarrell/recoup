import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, type Feedback, type FeedbackFields } from "@/lib/api";
import type { Rating } from "@/lib/constants";
import { queryKeys } from "@/lib/queryKeys";

// Your rating of one reply. A thumb is saved right away, so the note stays optional.
export function useReplyFeedback(caseId: string, eventSeq: number) {
  const queryClient = useQueryClient();
  const queryKey = queryKeys.feedback(caseId);
  const [isFormOpen, setIsFormOpen] = useState(false);

  const { data: feedback } = useQuery({
    queryKey,
    queryFn: () => api.listFeedback(caseId),
    staleTime: Infinity,
    select: (all) => all.find((one) => one.event_seq === eventSeq),
  });

  const replaceInCache = (changed: Feedback | null) =>
    queryClient.setQueryData<Feedback[]>(queryKey, (all = []) => [...all.filter((one) => one.event_seq !== eventSeq), ...(changed ? [changed] : [])]);

  const save = useMutation({ mutationFn: (fields: FeedbackFields) => api.giveFeedback(caseId, eventSeq, fields), onSuccess: replaceInCache });
  const takeBack = useMutation({ mutationFn: () => api.takeBackFeedback(caseId, eventSeq), onSuccess: () => replaceInCache(null) });

  return {
    feedback,
    isFormOpen,
    closeForm: () => setIsFormOpen(false),
    // Pressing the thumb that's already on takes it back.
    pickRating: (rating: Rating | undefined) => {
      setIsFormOpen(rating !== undefined);
      if (rating === undefined) takeBack.mutate();
      else save.mutate({ note: feedback?.note ?? "", share_case: feedback?.share_case ?? false, rating });
    },
    sendDetails: (details: Pick<FeedbackFields, "note" | "share_case">) =>
      feedback && save.mutate({ rating: feedback.rating, ...details }, { onSuccess: () => setIsFormOpen(false) }),
    isSaving: save.isPending || takeBack.isPending,
    isError: save.isError || takeBack.isError,
  };
}
