"use client";

import { useRouter } from "next/navigation";
import { useAttachments } from "@/hooks/useAttachments";
import { useCreateCase } from "@/hooks/useCaseMutations";
import { useLocalDraft } from "@/hooks/useLocalDraft";
import { useNewCaseMode } from "@/hooks/useNewCaseMode";
import { titleFromDescription } from "@/lib/caseText";
import { STORAGE_KEYS } from "@/lib/constants";
import { routes } from "@/lib/routes";
import { ModePicker } from "./ModePicker";
import { PromptBox } from "./PromptBox";

// One box. The first sentence names the case; everything typed or pasted goes to the agent.
export function NewCaseForm() {
  const router = useRouter();
  const createCase = useCreateCase();
  const [description, setDescription] = useLocalDraft(STORAGE_KEYS.newCaseDraft);

  const [mode, setMode] = useNewCaseMode();
  const attachments = useAttachments();

  const openCase = () =>
    createCase.mutate(
      {
        title: titleFromDescription(description, attachments.readyFiles[0]?.name),
        details: description.trim(),
        fileIds: attachments.readyFiles.map((file) => file.id),
        mode,
      },
      {
        onSuccess: (createdCase) => {
          setDescription("");
          attachments.clear();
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
      placeholder="Starz charged me $74.99 for another year. I forgot to cancel and never watch it."
      value={description}
      onValueChange={setDescription}
      attachments={attachments}
      isPending={createCase.isPending}
      onSubmit={openCase}
    >
      <ModePicker mode={mode} onPick={setMode} />
      {createCase.isError ? (
        <span role="alert" className="text-destructive">
          Couldn&apos;t open the case. Your text is saved here; try again.
        </span>
      ) : (
        <span className="font-normal">Attach the bill or receipt if you have it.</span>
      )}
    </PromptBox>
  );
}
