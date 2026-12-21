import { useEffect, useState } from "react";

// Long enough to fetch a password from somewhere else without losing the page.
const AWAY_AFTER_MS = 2 * 60_000;

// True once this tab has been in the background for a while, until you come back to it.
export function useIsTabAway(): boolean {
  const [isAway, setIsAway] = useState(false);

  useEffect(() => {
    let timer: number | undefined;
    const update = () => {
      window.clearTimeout(timer);
      if (document.hidden) timer = window.setTimeout(() => setIsAway(true), AWAY_AFTER_MS);
      else setIsAway(false);
    };
    update();
    document.addEventListener("visibilitychange", update);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", update);
    };
  }, []);

  return isAway;
}
