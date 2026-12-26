import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { api, type SignInFields } from "@/lib/api";
import type { PendingStep } from "@/lib/caseDigest";
import { SIGN_IN_PROBLEMS, SignInStatus } from "@/lib/constants";
import { queryKeys } from "@/lib/queryKeys";

// Sends what you typed on a sign-in card to the website, once. The form keeps it, not React's state,
// and it's cleared from there as soon as it's sent.
export function useSignInStep({ caseId, stepId }: PendingStep) {
  const queryClient = useQueryClient();
  const { mutate, data, isPending, isError } = useMutation({
    mutationFn: (fields: SignInFields) => api.signIn(caseId, stepId, fields),
    gcTime: 0,
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.caseEvents(caseId) }),
  });

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    mutate(Object.fromEntries(new FormData(form)) as SignInFields);
    for (const secret of form.querySelectorAll<HTMLInputElement>("[data-secret]")) secret.value = "";
  };

  // Once it's accepted, the card stays busy until the event that takes it away arrives.
  const isAccepted = data?.status === SignInStatus.SignedIn || data?.status === SignInStatus.AskedAgain;
  return {
    submit,
    isBusy: isPending || isAccepted,
    problem: isPending ? undefined : isError ? SIGN_IN_PROBLEMS.failed : data && SIGN_IN_PROBLEMS[data.status],
  };
}
