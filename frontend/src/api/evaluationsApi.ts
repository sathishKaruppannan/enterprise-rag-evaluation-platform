import { apiGet, apiPost } from "./client";
import type {
  EvaluationBatchListItem,
  EvaluationBatchResponse,
  EvaluationRequest,
  EvaluationRunDetail,
} from "../types/evaluations";

export function runEvaluation(payload: EvaluationRequest): Promise<EvaluationBatchResponse> {
  return apiPost<EvaluationBatchResponse>("/evaluations", payload);
}

export function listEvaluationBatches(): Promise<EvaluationBatchListItem[]> {
  return apiGet<EvaluationBatchListItem[]>("/evaluations");
}

export function getEvaluationResults(batchId: string): Promise<EvaluationRunDetail[]> {
  return apiGet<EvaluationRunDetail[]>(`/evaluations/${batchId}/results`);
}
