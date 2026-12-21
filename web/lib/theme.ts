// Light and dark mode, as the `dark` class on <html> that shadcn/ui's colors key off.
// THEME_INIT_SCRIPT sets it before first paint: the saved choice, or else the system setting.

import { STORAGE_KEYS } from "./constants";

const DARK = "dark";
const LIGHT = "light";

export const THEME_INIT_SCRIPT = `(function(){var saved=null;try{saved=localStorage.getItem(${JSON.stringify(
  STORAGE_KEYS.theme,
)})}catch(error){}var isDark=saved?saved==="${DARK}":matchMedia("(prefers-color-scheme: dark)").matches;document.documentElement.classList.toggle("${DARK}",isDark)})()`;

export function toggleTheme(): void {
  const isDark = document.documentElement.classList.toggle(DARK);
  try {
    localStorage.setItem(STORAGE_KEYS.theme, isDark ? DARK : LIGHT);
  } catch {
    // Private mode or storage disabled: the choice lasts for this page only.
  }
}
