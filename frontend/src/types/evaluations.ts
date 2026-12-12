// Mirrors backend/app/schemas/evaluation.py field-for-field.

export interface EvaluationRequest {
  dataset_version?: string;
  split?: string | null;
  category?: string | null;
  case_ids?: string[] | null;
}

export interface MetricScoreView {
  metric_name: string;
  metric_family: string;
  status: string;
  value: number | null;
  detail: string | null;
}

export interface EvaluationRunSummary {
  run_id: string;
  case_id: string;
  category: string;
  response_status: string;
  expected_response_status: string;
}

export interface EvaluationBatchResponse {
  batch_id: string;
  cases_run: number;
  runs: EvaluationRunSummary[];
}

export interface EvaluationRunDetail {
  run_id: string;
  case_id: string | null;
  category: string;
  question: string;
  generated_answer: string;
  response_status: string;
  expected_response_status: string | null;
  scores: MetricScoreView[];
}

export interface EvaluationBatchListItem {
  batch_id: string;
  dataset_version: string;
  cases_run: number;
  started_at: string;
}
