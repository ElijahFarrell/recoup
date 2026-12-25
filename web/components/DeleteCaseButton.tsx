import { useDeleteCase } from "@/hooks/useCaseMutations";
import { ConfirmDeleteButton } from "./ConfirmDeleteButton";

export function DeleteCaseButton({ caseId }: { caseId: string }) {
  const { mutate, isPending, isError } = useDeleteCase(caseId);
  return (
    <ConfirmDeleteButton
      label="Delete case"
      question="Delete this case?"
      isPending={isPending}
      isError={isError}
      onConfirm={() => mutate()}
      className="self-start"
    >
      The conversation, its files and any drafts are deleted for good, and your agent stops working on it. Emails already sent stay in your email account, and messages in Slack stay there.
      Facts you confirmed stay in Settings.
    </ConfirmDeleteButton>
  );
}
