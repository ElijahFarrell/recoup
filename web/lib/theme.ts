// Light and dark mode. With no saved choice the page follows the system setting (CSS handles
// that); a saved choice is put on <html data-theme> before first paint by THEME_INIT_SCRIPT.

import { STORAGE_KEYS } from "./constants";

const DARK = "dark";
const LIGHT = "light";

export const THEME_INIT_SCRIPT = `(function(){try{var theme=localStorage.getItem(${JSON.stringify(
  STORAGE_KEYS.theme,
)});if(theme)document.documentElement.setAttribute("data-theme",theme)}catch(error){}})()`;

function isDarkNow(): boolean {
  const savedTheme = document.documentElement.dataset.theme;
  return savedTheme ? savedTheme === DARK : window.matchMedia("(prefers-color-scheme: dark)").matches;
}

export function toggleTheme(): void {
  const nextTheme = isDarkNow() ? LIGHT : DARK;
  document.documentElement.dataset.theme = nextTheme;
  try {
    localStorage.setItem(STORAGE_KEYS.theme, nextTheme);
  } catch {
    // Private mode or storage disabled: the choice lasts for this page only.
  }
}
