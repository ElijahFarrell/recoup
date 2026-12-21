"use client";

import { useRef } from "react";
import { useAttachments } from "@/hooks/useAttachments";
import { useSendMessage, useSetMode } from "@/hooks/useCaseMutations";
import { useHotkeys } from "@/hooks/useHotkeys";
import { useLocalDraft } from "@/hooks/useLocalDraft";
import { type AgentMode, Hotkey, STORAGE_KEYS } from "@/lib/constants";
import { ModePicker } from "./ModePicker";
import { PromptBox } from "./PromptBox";

type ComposerProps = {
  caseId: string;
  mode: AgentMode;
  // A draft or a step is waiting on the user. Writing here settles it.
  isAgentWaiting: boolean;
  children?: React.ReactNode;
};

// "Tell the agent something": news from a phone call, a new document, a change of plan.
// It joins the case's inbox like any other input; the agent picks it up on its next run.
export function Composer({ caseId, mode, isAgentWaiting, children }: ComposerProps) {
  const sendMessage = useSendMessage(caseId);
  const setMode = useSetMode(caseId);
  const attachments = useAttachments();
  const [message, setMessage] = useLocalDraft(STORAGE_KEYS.caseMessageDraft(caseId));
  const fieldRef = useRef<HTMLTextAreaElement>(null);
  useHotkeys({ [Hotkey.TellAgent]: () => fieldRef.current?.focus() });

  const send = () =>
    sendMessage.mutate(
      { text: message.trim(), fileIds: attachments.readyFiles.map((file) => file.id) },
      {
        onSuccess: () => {
          setMessage("");
          attachments.clear();
        },
      },
    );

  return (
    <PromptBox
      ref={fieldRef}
      label="Tell the agent something"
      submitLabel="Send to agent"
      placeholder={isAgentWaiting ? "Reply here instead, or say what to change" : "Tell the agent something, or attach a bill"}
      value={message}
      onValueChange={setMessage}
      attachments={attachments}
      isPending={sendMessage.isPending}
      onSubmit={send}
    >
      <ModePicker mode={mode} onPick={(nextMode) => setMode.mutate(nextMode)} isPending={setMode.isPending} />
      {children}
      {sendMessage.isError && (
        <span role="alert" className="text-destructive">
          Couldn&apos;t send that. Your message is still here; try again.
        </span>
      )}
      {setMode.isError && (
        <span role="alert" className="text-destructive">
          Couldn&apos;t change the mode. Try again.
        </span>
      )}
    </PromptBox>
  );
}
