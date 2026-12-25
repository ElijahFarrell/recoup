import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";

export function useSlack() {
  return useQuery({ queryKey: queryKeys.slack, queryFn: api.getSlack }).data;
}

// Leaves the app for Slack's own page, which sends you back to Settings.
export function useConnectSlack() {
  return useMutation({ mutationFn: api.connectSlack, onSuccess: ({ sign_in_url }) => window.location.assign(sign_in_url) });
}

export function useDisconnectSlack() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: api.disconnectSlack,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.slack }),
  });
}
