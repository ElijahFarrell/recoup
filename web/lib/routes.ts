import type { SettingsSection } from "./constants";

export const routes = {
  home: "/",
  newCase: "/new",
  settings: (section: SettingsSection) => `/settings/${section}`,
  case: (caseId: string) => `/cases/${caseId}`,
};
