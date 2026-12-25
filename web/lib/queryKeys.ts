// TanStack Query keys, in one place so the hooks that read and the SSE stream that writes agree.

export const queryKeys = {
  account: ["account"] as const,
  allowance: ["allowance"] as const,
  cases: ["cases"] as const,
  connectors: ["connectors"] as const,
  playbooks: ["playbooks"] as const,
  memory: ["memory"] as const,
  browser: ["browser"] as const,
  liveView: (caseId: string) => ["live-view", caseId] as const,
  slack: ["slack"] as const,
  findings: ["findings"] as const,
  replyCheck: ["reply-check"] as const,
  case: (caseId: string) => ["case", caseId] as const,
  feedback: (caseId: string) => ["feedback", caseId] as const,
  reports: ["reports"] as const,
  report: (reportId: string) => ["reports", reportId] as const,
  liveReply: (caseId: string) => ["live-reply", caseId] as const,
  caseEvents: (caseId: string) => ["case-events", caseId] as const,
};
