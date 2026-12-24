import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";

export function usePlaybooks() {
  return useQuery({ queryKey: queryKeys.playbooks, queryFn: api.listPlaybooks, staleTime: Infinity });
}
