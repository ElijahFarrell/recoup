"use client";

import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ApiError } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";

const MAX_RETRIES = 3;

function makeQueryClient() {
  const queryClient: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      // The session ended while the app was open. Asking who's signed in brings up the sign-in screen.
      onError: (error, query) => {
        if (error instanceof ApiError && error.isSignedOut && query.queryKey[0] !== queryKeys.account[0]) {
          void queryClient.invalidateQueries({ queryKey: queryKeys.account });
        }
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: 5_000,
        // Asking again won't make a missing case appear or sign you in.
        retry: (failureCount, error) =>
          !(error instanceof ApiError && (error.isNotFound || error.isSignedOut)) && failureCount < MAX_RETRIES,
      },
    },
  });
  return queryClient;
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(makeQueryClient);
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>{children}</TooltipProvider>
    </QueryClientProvider>
  );
}
