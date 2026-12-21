import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";

export function useAgentBrowser() {
  return useQuery({ queryKey: queryKeys.browser, queryFn: api.getBrowser }).data;
}

export function useForgetBrowserLogins() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: api.forgetBrowserLogins,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.browser }),
  });
}

// The agent's first call to open a page shows up a few seconds before the browser is running, or
// while another case still has it.
const OPENING_RETRIES = 8;
const OPENING_RETRY_MS = 1_000;

// Where to watch and use the browser. Whoever has the address can use it too, so it's dropped as
// soon as nothing shows it.
export function useLiveView(caseId: string, stepId?: string) {
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: queryKeys.liveView(caseId),
    queryFn: () => api.viewBrowser({ caseId, stepId }),
    staleTime: Infinity,
    gcTime: 0,
    retry: OPENING_RETRIES,
    retryDelay: OPENING_RETRY_MS,
  });
  return { url: data?.live_view_url, error, isLoading: isFetching, reload: () => refetch() };
}
