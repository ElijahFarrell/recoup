import { useEffect, useRef } from "react";
import { LiveViewMessage } from "@/lib/constants";

const MAX_TRIES_IN_A_ROW = 3;

// Connects the live view again when its connection fails, which happens now and then in Firefox.
// Put the returned ref on the live view's iframe.
export function useReconnect(reload: () => void) {
  const frame = useRef<HTMLIFrameElement>(null);
  const tries = useRef(0);

  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      if (!frame.current || event.source !== frame.current.contentWindow) return;
      if (event.data?.type === LiveViewMessage.Playing) tries.current = 0;
      if (event.data?.type === LiveViewMessage.ConnectionFailed && tries.current < MAX_TRIES_IN_A_ROW) {
        tries.current += 1;
        reload();
      }
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [reload]);

  return frame;
}
