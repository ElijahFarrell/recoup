import { useMutation, useQuery } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";

// Who's signed in. Asked once; asked again when any other request says the session is over (see
// providers.tsx).
export function useAccount() {
  const accountQuery = useQuery({ queryKey: queryKeys.account, queryFn: api.getAccount, staleTime: Infinity });
  return {
    account: accountQuery.data,
    isSignedOut: accountQuery.error instanceof ApiError && accountQuery.error.isSignedOut,
  };
}

// Leaves the app, so nothing of this account stays in memory for the next one.
export function useSignOut() {
  return useMutation({ mutationFn: api.signOut, onSuccess: ({ url }) => window.location.assign(url) });
}

export function useDeleteAccount() {
  return useMutation({
    mutationFn: api.deleteAccount,
    onSuccess: ({ url }) => {
      localStorage.clear(); // unsent drafts
      window.location.assign(url);
    },
  });
}
