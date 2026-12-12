import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getEvaluationResults, listEvaluationBatches, runEvaluation } from "../api/evaluationsApi";

export function useEvaluationBatches() {
  return useQuery({ queryKey: ["evaluation-batches"], queryFn: listEvaluationBatches });
}

export function useEvaluationResults(batchId: string | undefined) {
  return useQuery({
    queryKey: ["evaluation-results", batchId],
    queryFn: () => getEvaluationResults(batchId as string),
    enabled: batchId !== undefined,
  });
}

export function useRunEvaluation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: runEvaluation,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["evaluation-batches"] });
    },
  });
}
