import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Fact, type FactFields } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";

export function useMemory() {
  return useQuery({ queryKey: queryKeys.memory, queryFn: api.listFacts });
}

// Adds a fact, or changes the one given.
export function useSaveFact(fact?: Fact) {
  return useMemoryChange((fields: FactFields) => (fact ? api.editFact(fact.id, fields) : api.addFact(fields)));
}

export function useConfirmFact() {
  return useMemoryChange(api.confirmFact);
}

export function useForgetFact() {
  return useMemoryChange(api.forgetFact);
}

// One change can touch two facts, because a new one ends the old one. So load the list again.
function useMemoryChange<Input, Result>(mutationFn: (input: Input) => Promise<Result>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn, onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.memory }) });
}
