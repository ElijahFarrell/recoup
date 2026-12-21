"use client";

import { useRouter } from "next/navigation";
import { useCreateCase } from "@/hooks/useCaseMutations";
import { useLocalDraft } from "@/hooks/useLocalDraft";
import { titleFromDescription } from "@/lib/caseText";
import { STORAGE_KEYS } from "@/lib/constants";
import { routes } from "@/lib/routes";
import { PromptBox } from "./PromptBox";

// One box. The first sentence names the case; everything typed or pasted goes to the agent.
export function NewCaseForm() {
  const router = useRouter();
  const createCase = useCreateCase();
  const [description, setDescription] = useLocalDraft(STORAGE_KEYS.newCaseDraft);

  const openCase = () =>
    createCase.mutate(
      { title: titleFromDescription(description), details: description.trim() },
      {
        onSuccess: (createdCase) => {
          setDescription("");
          router.push(routes.case(createdCase.id));
        },
      },
    );

  return (
    <PromptBox
      label="Describe the problem"
      submitLabel="Open case"
      autoFocus
      className="min-h-28"
      placeholder="Acme Health billed me twice for my 11/3 visit, $340 each. My EOB says I owe $340 total."
      value={description}
      onValueChange={setDescription}
      isPending={createCase.isPending}
      onSubmit={openCase}
    >
      {createCase.isError ? (
        <span role="alert" className="text-destructive">
          Couldn&apos;t open the case. Your text is saved here; try again.
        </span>
      ) : (
        <span className="font-normal">Amounts, dates and account numbers help.</span>
      )}
    </PromptBox>
  );
}
