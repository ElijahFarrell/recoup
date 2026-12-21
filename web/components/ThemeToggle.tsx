"use client";

import { toggleTheme } from "@/lib/theme";
import styles from "./ThemeToggle.module.css";

// Both icons render; CSS shows the one for the theme you'd switch to.
export function ThemeToggle() {
  return (
    <button type="button" className={styles.toggle} onClick={toggleTheme} aria-label="Switch between light and dark">
      <svg className={styles.moon} viewBox="0 0 20 20" aria-hidden>
        <path d="M15.5 12.6A6.5 6.5 0 0 1 7.4 4.5a6.5 6.5 0 1 0 8.1 8.1Z" />
      </svg>
      <svg className={styles.sun} viewBox="0 0 20 20" aria-hidden>
        <circle cx="10" cy="10" r="3.4" />
        <path d="M10 2.5v1.8M10 15.7v1.8M2.5 10h1.8M15.7 10h1.8M4.7 4.7l1.3 1.3M14 14l1.3 1.3M4.7 15.3 6 14M14 6l1.3-1.3" />
      </svg>
    </button>
  );
}
