import { usePathname } from "next/navigation";
import { SettingsSection } from "@/lib/constants";
import { routes } from "@/lib/routes";

// The open section, kept in the address so a reload or a shared link lands on it.
export function useSettingsSection(): [SettingsSection, (section: SettingsSection) => void] {
  const pathname = usePathname();
  const section = Object.values(SettingsSection).find((option) => pathname === routes.settings(option)) ?? SettingsSection.General;

  // Not a router navigation: that would open the pop-up over the Settings page, and going back
  // would step through the sections instead of closing it.
  const pickSection = (nextSection: SettingsSection) => window.history.replaceState(null, "", routes.settings(nextSection));
  return [section, pickSection];
}
