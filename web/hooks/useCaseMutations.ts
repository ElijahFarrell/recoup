import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { api, type RecoupCase } from "@/lib/api";
import { type AgentMode, type Decision, STORAGE_KEYS, type StepOutcome } from "@/lib/constants";
import { queryKeys } from "@/lib/queryKeys";
import { routes } from "@/lib/routes";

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

type FinishStepVariables = { caseId: string; stepId: string; outcome: StepOutcome; note?: string };

export function useFinishStep() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ caseId, stepId, outcome, note }: FinishStepVariables) => api.finishStep(caseId, stepId, outcome, note),
    onSettled: (_step, _error, { caseId }) => queryClient.invalidateQueries({ queryKey: queryKeys.caseEvents(caseId) }),
  });
}

export function useSendMessage(caseId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ text, fileIds }: { text: string; fileIds: string[] }) => api.sendMessage(caseId, text, fileIds),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.caseEvents(caseId) }),
  });
}

export function useSetMode(caseId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (mode: AgentMode) => api.setMode(caseId, mode),
    onSuccess: (updatedCase: RecoupCase) => queryClient.setQueryData(queryKeys.case(caseId), updatedCase),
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
    mutationFn: api.createCase,
    onSuccess: (createdCase: RecoupCase) => {
      queryClient.setQueryData(queryKeys.case(createdCase.id), createdCase);
      return queryClient.invalidateQueries({ queryKey: queryKeys.cases });
    },
  });
}

export function useDeleteCase(caseId: string) {
  const queryClient = useQueryClient();
  const router = useRouter();
  return useMutation({
    mutationFn: () => api.deleteCase(caseId),
    onSuccess: () => {
      queryClient.setQueryData<RecoupCase[]>(queryKeys.cases, (cases) => cases?.filter((recoupCase) => recoupCase.id !== caseId));
      localStorage.removeItem(STORAGE_KEYS.caseMessageDraft(caseId));
      router.replace(routes.home);
      // Facts it was still asking about are gone, and the ones you confirmed no longer link to it.
      return queryClient.invalidateQueries({ queryKey: queryKeys.memory });
    },
  });
}
