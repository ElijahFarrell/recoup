import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { ConnectorName } from "@/lib/constants";
import { queryKeys } from "@/lib/queryKeys";

const STALE_AFTER_MS = 60_000;

// The accounts you've connected. Refetched when you come back to the tab, which is what happens
// after signing in somewhere else.
export function useConnectors() {
  const connectorsQuery = useQuery({ queryKey: queryKeys.connectors, queryFn: api.listConnectors, staleTime: STALE_AFTER_MS });
  return {
    connectors: connectorsQuery.data?.connectors ?? [],
    isAvailable: connectorsQuery.data?.available,
    hasGmail: connectorsQuery.data?.connectors.some((connector) => connector.name === ConnectorName.Gmail && connector.connected),
    isLoading: connectorsQuery.isPending,
    isError: connectorsQuery.isError,
  };
}

// Connecting leaves the app for the provider's sign-in page, which sends you back here.
export function useConnect() {
  return useMutation({
    mutationFn: api.connect,
    onSuccess: ({ sign_in_url }) => window.location.assign(sign_in_url),
  });
}

export function useSetDefaultAccount() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: api.setDefaultAccount,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.connectors }),
  });
}

export function useDisconnect() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: api.disconnect,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.connectors }),
  });
}
