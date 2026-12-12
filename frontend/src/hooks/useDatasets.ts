import { useQuery } from "@tanstack/react-query";
import { listDatasetCases, listDatasets } from "../api/datasetsApi";

export function useDatasets() {
  return useQuery({ queryKey: ["datasets"], queryFn: listDatasets });
}

export function useDatasetCases(
  version: string | undefined,
  params: { split?: string; category?: string } = {},
) {
  return useQuery({
    queryKey: ["dataset-cases", version, params],
    queryFn: () => listDatasetCases(version as string, params),
    enabled: version !== undefined,
  });
}
