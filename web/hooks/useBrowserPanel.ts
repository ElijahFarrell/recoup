import { useEffect, useState } from "react";
import type { CaseDigest } from "@/lib/caseDigest";
import { AgentTool } from "@/lib/constants";

// Covers the pause between your answer and the agent's next click, and leaves the last page up
// long enough to read.
const STAYS_OPEN_FOR_MS = 60_000;

// Whether the browser shows next to the chat. It opens by itself when the agent goes to a website
// or needs you on one, and closes a while after. Hide or show it yourself, and it stays that way.
export function useBrowserPanel(digest: CaseDigest | null) {
  const [userChoice, setUserChoice] = useState<boolean | null>(null);
  const [isLingering, setIsLingering] = useState(false);

  const step = digest?.pendingSteps.find((pendingStep) => pendingStep.inBrowser);
  const isAskingToPress = digest?.pendingApprovals.some((approval) =>
    approval.actionRequests.some((action) => action.name === AgentTool.PressFinalButton),
  );
  const isNeeded = Boolean(digest?.isBrowsing || step || isAskingToPress);

  useEffect(() => {
    if (isNeeded) {
      setIsLingering(true);
      return;
    }
    const timer = window.setTimeout(() => setIsLingering(false), STAYS_OPEN_FOR_MS);
    return () => window.clearTimeout(timer);
  }, [isNeeded]);

  const isOpen = userChoice ?? (isNeeded || isLingering);
  return {
    isOpen,
    stepId: step?.stepId,
    hide: () => setUserChoice(false),
    // Only when there may be a page to bring back.
    show: digest?.hasUsedBrowser && !isOpen ? () => setUserChoice(true) : undefined,
  };
}
