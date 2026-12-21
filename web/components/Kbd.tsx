import styles from "./Kbd.module.css";

// A keyboard shortcut hint. Hidden on touch screens, where there is no keyboard to press.
export function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className={styles.kbd} aria-hidden>
      {children}
    </kbd>
  );
}
