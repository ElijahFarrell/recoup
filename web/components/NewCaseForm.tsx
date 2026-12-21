"use client";

import { useRouter } from "next/navigation";
import { useCreateCase } from "@/hooks/useCaseMutations";
import { useLocalDraft } from "@/hooks/useLocalDraft";
import { titleFromDescription } from "@/lib/caseText";
import { STORAGE_KEYS } from "@/lib/constants";
import { routes } from "@/lib/routes";
import styles from "./NewCaseForm.module.css";

// One box. The first sentence names the case; everything typed or pasted goes to the agent.
export function NewCaseForm({ autoFocus = false }: { autoFocus?: boolean }) {
  const router = useRouter();
  const createCase = useCreateCase();
  const [description, setDescription] = useLocalDraft(STORAGE_KEYS.newCaseDraft);
  const title = titleFromDescription(description);

  const submit = () => {
    if (!title || createCase.isPending) return;
    createCase.mutate(
      { title, details: description.trim() },
      {
        onSuccess: (createdCase) => {
          setDescription("");
          router.push(routes.case(createdCase.id));
        },
      },
    );
  };

  return (
    <form
      className={styles.form}
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <label htmlFor="case-description" className="visually-hidden">
        Describe the problem
      </label>
      <textarea
        id="case-description"
        className={`field ${styles.description}`}
        rows={6}
        autoFocus={autoFocus}
        placeholder={
          "Acme Health billed me twice for my 11/3 visit, $340 each. My EOB says I owe $340 total.\n\nPaste the bill, the EOB or any emails here too."
        }
        value={description}
        onChange={(event) => setDescription(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
            event.preventDefault();
            submit();
          }
        }}
      />
      <div className={styles.footer}>
        <p className={styles.preview} aria-live="polite">
          {title ? (
            <>
              The case will be called <span className={styles.previewTitle}>{title}</span>
            </>
          ) : (
            "Write it the way you'd explain it to a friend. Amounts, dates and account numbers help."
          )}
        </p>
        <button type="submit" className="button button-primary" disabled={!title || createCase.isPending}>
          {createCase.isPending ? "Opening…" : "Open case"}
        </button>
      </div>
      {createCase.isError && (
        <p role="alert" className={styles.error}>
          Couldn&apos;t open the case: Chase didn&apos;t answer. Your text is saved here; try again.
        </p>
      )}
    </form>
  );
}
