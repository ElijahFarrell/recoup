"use client";

import { MessageScrollerItem } from "@/components/ui/message-scroller";
import { useLiveReply } from "@/hooks/useLiveReply";
import { AgentReply } from "./AgentReply";

// The reply being written right now, after everything in the timeline. The finished message
// takes its place there.
export function LiveReply({ caseId }: { caseId: string }) {
  const text = useLiveReply(caseId);
  if (!text) return null;
  return (
    <MessageScrollerItem messageId="live-reply" aria-busy>
      <AgentReply text={text} />
    </MessageScrollerItem>
  );
}
