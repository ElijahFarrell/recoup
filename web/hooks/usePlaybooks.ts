import { type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Playbook } from "@/lib/api";
import type { CaseType } from "@/lib/constants";
import { queryKeys } from "@/lib/queryKeys";

export function usePlaybooks() {
  return useQuery({ queryKey: queryKeys.playbooks, queryFn: api.listPlaybooks, staleTime: Infinity });
}

export function useSavePlaybook(caseType: CaseType) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (instructions: string) => api.savePlaybook(caseType, instructions),
    onSuccess: (playbook) => showPlaybook(queryClient, playbook),
  });
}

export function useResetPlaybook(caseType: CaseType) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.resetPlaybook(caseType),
    onSuccess: (playbook) => showPlaybook(queryClient, playbook),
  });
}

function showPlaybook(queryClient: QueryClient, changed: Playbook) {
  queryClient.setQueryData<Playbook[]>(queryKeys.playbooks, (playbooks) =>
    playbooks?.map((playbook) => (playbook.case_type === changed.case_type ? changed : playbook)),
  );
}
