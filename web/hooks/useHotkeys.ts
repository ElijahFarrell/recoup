import { useEffect, useRef } from "react";
import type { Hotkey } from "@/lib/constants";

function isTypingInto(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));
}

// Single-key shortcuts (no modifiers), ignored while the user is typing in a field.
export function useHotkeys(bindings: Partial<Record<Hotkey, () => void>>, enabled = true): void {
  // Keep the latest handlers without re-subscribing on every render.
  const bindingsRef = useRef(bindings);
  useEffect(() => {
    bindingsRef.current = bindings;
  });

  useEffect(() => {
    if (!enabled) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey || event.defaultPrevented || isTypingInto(event.target)) return;
      const handler = bindingsRef.current[event.key.toLowerCase() as Hotkey];
      if (!handler) return;
      event.preventDefault();
      handler();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [enabled]);
}
