import { apiGet } from "./client";
import type { DatasetVersionSummary, EvaluationCaseView } from "../types/datasets";

export function listDatasets(): Promise<DatasetVersionSummary[]> {
  return apiGet<DatasetVersionSummary[]>("/datasets");
}

export function listDatasetCases(
  version: string,
  params: { split?: string; category?: string } = {},
): Promise<EvaluationCaseView[]> {
  return apiGet<EvaluationCaseView[]>(`/datasets/${version}/cases`, { ...params });
}
