import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";
import { useConnectors } from "./useConnectors";

const CHECK_EVERY_MS = 5 * 60_000;

// Looks for answers from companies while the app is open, and right away when you come back to it.
// A new one arrives through the event stream like everything else, so there's nothing to return.
export function useReplyCheck({ hasOpenCases }: { hasOpenCases: boolean }) {
  const { hasGmail } = useConnectors();
  useQuery({
    queryKey: queryKeys.replyCheck,
    queryFn: api.checkReplies,
    enabled: hasOpenCases && hasGmail === true,
    refetchInterval: CHECK_EVERY_MS,
    staleTime: CHECK_EVERY_MS,
  });
}
