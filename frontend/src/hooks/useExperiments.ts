import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  compareExperiments,
  createExperiment,
  getExperiment,
  getExperimentResults,
  listExperiments,
  runExperiment,
} from "../api/experimentsApi";
import type { ExperimentRunRequest } from "../types/experiments";

export function useExperiments() {
  return useQuery({ queryKey: ["experiments"], queryFn: listExperiments });
}

export function useExperiment(id: string | undefined) {
  return useQuery({
    queryKey: ["experiments", id],
    queryFn: () => getExperiment(id as string),
    enabled: id !== undefined,
  });
}

export function useExperimentResults(id: string | undefined) {
  return useQuery({
    queryKey: ["experiment-results", id],
    queryFn: () => getExperimentResults(id as string),
    enabled: id !== undefined,
  });
}

export function useCreateExperiment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createExperiment,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["experiments"] });
    },
  });
}

export function useRunExperiment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload?: ExperimentRunRequest }) =>
      runExperiment(id, payload),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ["experiments"] });
      void queryClient.invalidateQueries({ queryKey: ["experiments", variables.id] });
    },
  });
}

export function useCompareExperiments() {
  return useMutation({ mutationFn: compareExperiments });
}
