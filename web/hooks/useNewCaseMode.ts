import { useEffect, useState } from "react";
import { AgentMode, STORAGE_KEYS } from "@/lib/constants";

// The mode for the next new case: whatever you picked last. Full access is never remembered, so
// each case gets it only on purpose.
export function useNewCaseMode(): [AgentMode, (mode: AgentMode) => void] {
  const [mode, setMode] = useState<AgentMode>(AgentMode.Auto);

  // Read after mount: the server render has no localStorage, and both renders must match.
  useEffect(() => {
    if (localStorage.getItem(STORAGE_KEYS.newCaseMode) === AgentMode.Ask) setMode(AgentMode.Ask);
  }, []);

  const pickMode = (nextMode: AgentMode) => {
    setMode(nextMode);
    if (nextMode !== AgentMode.FullAccess) localStorage.setItem(STORAGE_KEYS.newCaseMode, nextMode);
  };
  return [mode, pickMode];
}
