import { useEffect, useState } from "react";

// Text the user is still writing, kept in localStorage so a refresh or a closed tab loses nothing.
export function useLocalDraft(storageKey: string): [string, (draft: string) => void] {
  const [draft, setDraft] = useState("");

  // Read after mount: the server render has no localStorage, and both renders must match.
  useEffect(() => {
    setDraft(readStoredDraft(storageKey));
  }, [storageKey]);

  const updateDraft = (nextDraft: string) => {
    setDraft(nextDraft);
    try {
      if (nextDraft) localStorage.setItem(storageKey, nextDraft);
      else localStorage.removeItem(storageKey);
    } catch {
      // Storage full or disabled: the draft still lives in memory.
    }
  };

  return [draft, updateDraft];
}

function readStoredDraft(storageKey: string): string {
  try {
    return localStorage.getItem(storageKey) ?? "";
  } catch {
    return "";
  }
}
