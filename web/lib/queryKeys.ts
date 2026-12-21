// TanStack Query keys, in one place so the hooks that read and the SSE stream that writes agree.

export const queryKeys = {
  cases: ["cases"] as const,
  case: (caseId: string) => ["case", caseId] as const,
  caseEvents: (caseId: string) => ["case-events", caseId] as const,
};
