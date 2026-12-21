"use client";

import { useRef } from "react";
import { useSendMessage } from "@/hooks/useCaseMutations";
import { useHotkeys } from "@/hooks/useHotkeys";
import { useLocalDraft } from "@/hooks/useLocalDraft";
import { Hotkey, STORAGE_KEYS } from "@/lib/constants";
import { Kbd } from "./Kbd";
import styles from "./Composer.module.css";

// "Tell the agent something": news from a phone call, a new document, a change of plan.
// It joins the case's inbox like any other input; the agent picks it up on its next run.
export function Composer({ caseId }: { caseId: string }) {
  const sendMessage = useSendMessage(caseId);
  const [message, setMessage] = useLocalDraft(STORAGE_KEYS.caseMessageDraft(caseId));
  const fieldRef = useRef<HTMLTextAreaElement>(null);
  useHotkeys({ [Hotkey.TellAgent]: () => fieldRef.current?.focus() });

  const submit = () => {
    const text = message.trim();
    if (!text || sendMessage.isPending) return;
    sendMessage.mutate(text, { onSuccess: () => setMessage("") });
  };

  return (
    <form
      className={styles.composer}
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <label htmlFor="tell-the-agent" className={styles.label}>
        Tell the agent something <Kbd>{Hotkey.TellAgent}</Kbd>
      </label>
      <textarea
        id="tell-the-agent"
        ref={fieldRef}
        className={`field ${styles.field}`}
        rows={2}
        placeholder="They called and said a refund is on the way. Or: here's the new statement…"
        value={message}
        onChange={(event) => setMessage(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            submit();
          }
        }}
      />
      <div className={styles.footer}>
        <p className={`${styles.hint} ${sendMessage.isError ? styles.hintError : ""}`} role={sendMessage.isError ? "alert" : undefined}>
          {sendMessage.isError
            ? "Couldn't reach Chase. Your message is still here; try again."
            : "Enter sends it, Shift+Enter adds a line. Drafts are kept if you leave."}
        </p>
        <button type="submit" className="button button-quiet" disabled={!message.trim() || sendMessage.isPending}>
          {sendMessage.isPending ? "Sending…" : "Send to agent"}
        </button>
      </div>
    </form>
  );
}
