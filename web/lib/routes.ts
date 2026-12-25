import type { SettingsSection } from "./constants";

export const routes = {
  home: "/",
  newCase: "/new",
  privacy: "/privacy",
  settings: (section: SettingsSection) => `/settings/${section}`,
  reports: "/reports",
  report: (reportId: string) => `/reports/${reportId}`,
  case: (caseId: string) => `/cases/${caseId}`,
};
