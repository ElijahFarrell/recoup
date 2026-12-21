"use client";

import { MoonIcon, SunIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { toggleTheme } from "@/lib/theme";

// Both icons render; CSS shows the one for the theme you'd switch to.
export function ThemeToggle() {
  return (
    <Button variant="ghost" size="icon-sm" onClick={toggleTheme} aria-label="Switch between light and dark">
      <MoonIcon className="dark:hidden" />
      <SunIcon className="hidden dark:block" />
    </Button>
  );
}
