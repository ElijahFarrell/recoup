"use client";

import { useRef } from "react";
import { useSendMessage } from "@/hooks/useCaseMutations";
import { useHotkeys } from "@/hooks/useHotkeys";
import { useLocalDraft } from "@/hooks/useLocalDraft";
import { Hotkey, STORAGE_KEYS } from "@/lib/constants";
import { PromptBox } from "./PromptBox";

// "Tell the agent something": news from a phone call, a new document, a change of plan.
// It joins the case's inbox like any other input; the agent picks it up on its next run.
export function Composer({ caseId, children }: { caseId: string; children?: React.ReactNode }) {
  const sendMessage = useSendMessage(caseId);
  const [message, setMessage] = useLocalDraft(STORAGE_KEYS.caseMessageDraft(caseId));
  const fieldRef = useRef<HTMLTextAreaElement>(null);
  useHotkeys({ [Hotkey.TellAgent]: () => fieldRef.current?.focus() });

  return (
    <PromptBox
      ref={fieldRef}
      label="Tell the agent something"
      submitLabel="Send to agent"
      placeholder="Tell the agent something, or paste a new statement"
      value={message}
      onValueChange={setMessage}
      isPending={sendMessage.isPending}
      onSubmit={() => sendMessage.mutate(message.trim(), { onSuccess: () => setMessage("") })}
    >
      {children}
      {sendMessage.isError && (
        <span role="alert" className="text-destructive">
          Couldn&apos;t reach Chase. Your message is still here; try again.
        </span>
      )}
    </PromptBox>
  );
}
