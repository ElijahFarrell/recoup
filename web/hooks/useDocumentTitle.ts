import { useEffect } from "react";

const APP_NAME = "Recoup";

// Names the browser tab after what's on screen, so several open cases are easy to tell apart.
export function useDocumentTitle(title: string | undefined): void {
  useEffect(() => {
    document.title = title ? `${title} – ${APP_NAME}` : APP_NAME;
  }, [title]);
}
