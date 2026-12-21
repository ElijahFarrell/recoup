export const routes = {
  home: "/",
  newCase: "/new",
  connectors: "/connectors",
  case: (caseId: string) => `/cases/${caseId}`,
};
