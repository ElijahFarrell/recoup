import { useEffect, useState } from "react";
import { Theme } from "@/lib/constants";
import { applyTheme, savedTheme } from "@/lib/theme";

export function useTheme(): [Theme, (theme: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(Theme.System);

  // Read after mount: the server render has no localStorage, and both renders must match.
  useEffect(() => setTheme(savedTheme()), []);

  const pickTheme = (nextTheme: Theme) => {
    setTheme(nextTheme);
    applyTheme(nextTheme);
  };
  return [theme, pickTheme];
}
