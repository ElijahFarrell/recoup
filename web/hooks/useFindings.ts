import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Finding } from "@/lib/api";
import type { FindingDecision } from "@/lib/constants";
import { queryKeys } from "@/lib/queryKeys";

export function useFindings() {
  return useQuery({ queryKey: queryKeys.findings, queryFn: api.listFindings }).data ?? [];
}

export function useScanEmail() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: api.scanEmail,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.findings }),
  });
}

export function useDecideFinding() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ findingId, decision }: { findingId: string; decision: FindingDecision }) => api.decideFinding(findingId, decision),
    onSuccess: (decided) => {
      queryClient.setQueryData<Finding[]>(queryKeys.findings, (findings) => findings?.filter((finding) => finding.id !== decided.id));
      return queryClient.invalidateQueries({ queryKey: queryKeys.cases });
    },
  });
}
