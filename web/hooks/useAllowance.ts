import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";

// How much of this month's free allowance is used. Every run changes it, so it's asked again each
// time it's shown.
export function useAllowance() {
  return useQuery({ queryKey: queryKeys.allowance, queryFn: api.getAllowance, staleTime: 0 }).data;
}
