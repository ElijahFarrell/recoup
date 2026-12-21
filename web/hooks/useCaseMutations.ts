import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type ChaseCase } from "@/lib/api";
import type { Decision } from "@/lib/constants";
import { queryKeys } from "@/lib/queryKeys";

// Every write goes into the case's inbox and shows up as events. After each one, catch the
// event log up right away instead of waiting for the next poll or SSE tick.

type DecideApprovalVariables = { approvalId: string; caseId: string; decision: Decision; note?: string };

export function useDecideApproval() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ approvalId, decision, note }: DecideApprovalVariables) => api.decideApproval(approvalId, decision, note),
    onSettled: (_approval, _error, { caseId }) => queryClient.invalidateQueries({ queryKey: queryKeys.caseEvents(caseId) }),
  });
}

export function useSendMessage(caseId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (text: string) => api.sendMessage(caseId, text),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.caseEvents(caseId) }),
  });
}

export function useSimulateInboundEmail(caseId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (email: { fromAddress: string; subject: string; body: string }) => api.simulateInboundEmail(caseId, email),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.caseEvents(caseId) }),
  });
}

export function useCreateCase() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ title, details }: { title: string; details: string }) => api.createCase(title, details),
    onSuccess: (createdCase: ChaseCase) => {
      queryClient.setQueryData(queryKeys.case(createdCase.id), createdCase);
      return queryClient.invalidateQueries({ queryKey: queryKeys.cases });
    },
  });
}
