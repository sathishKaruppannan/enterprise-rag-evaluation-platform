import { apiGet, apiPost } from "./client";
import type {
  ExperimentCompareRequest,
  ExperimentCompareResponse,
  ExperimentCreateRequest,
  ExperimentRunRequest,
  ExperimentRunResponse,
  ExperimentSummary,
} from "../types/experiments";
import type { EvaluationRunDetail } from "../types/evaluations";

export function createExperiment(payload: ExperimentCreateRequest): Promise<ExperimentSummary> {
  return apiPost<ExperimentSummary>("/experiments", payload);
}

export function listExperiments(): Promise<ExperimentSummary[]> {
  return apiGet<ExperimentSummary[]>("/experiments");
}

export function getExperiment(id: string): Promise<ExperimentSummary> {
  return apiGet<ExperimentSummary>(`/experiments/${id}`);
}

export function runExperiment(
  id: string,
  payload: ExperimentRunRequest = {},
): Promise<ExperimentRunResponse> {
  return apiPost<ExperimentRunResponse>(`/experiments/${id}/run`, payload);
}

export function getExperimentResults(id: string): Promise<EvaluationRunDetail[]> {
  return apiGet<EvaluationRunDetail[]>(`/experiments/${id}/results`);
}

export function compareExperiments(
  payload: ExperimentCompareRequest,
): Promise<ExperimentCompareResponse> {
  return apiPost<ExperimentCompareResponse>("/experiments/compare", payload);
}
