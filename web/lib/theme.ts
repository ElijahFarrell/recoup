// Light and dark mode, as the `dark` class on <html> that shadcn/ui's colors key off.
// THEME_INIT_SCRIPT sets it before first paint: the saved choice, or else the system setting.

import { STORAGE_KEYS, Theme } from "./constants";

const DARK_CLASS = "dark";
const SYSTEM_IS_DARK = "(prefers-color-scheme: dark)";

export const THEME_INIT_SCRIPT = `(function(){var saved=null;try{saved=localStorage.getItem(${JSON.stringify(
  STORAGE_KEYS.theme,
)})}catch(error){}var isDark=saved?saved==="${Theme.Dark}":matchMedia("${SYSTEM_IS_DARK}").matches;document.documentElement.classList.toggle("${DARK_CLASS}",isDark)})()`;

export function savedTheme(): Theme {
  try {
    const saved = localStorage.getItem(STORAGE_KEYS.theme);
    return Object.values(Theme).find((theme) => theme === saved) ?? Theme.System;
  } catch {
    return Theme.System;
  }
}

export function applyTheme(theme: Theme): void {
  const isDark = theme === Theme.System ? matchMedia(SYSTEM_IS_DARK).matches : theme === Theme.Dark;
  document.documentElement.classList.toggle(DARK_CLASS, isDark);
  try {
    if (theme === Theme.System) localStorage.removeItem(STORAGE_KEYS.theme);
    else localStorage.setItem(STORAGE_KEYS.theme, theme);
  } catch {
    // Private mode or storage disabled: the choice lasts for this page only.
  }
}
