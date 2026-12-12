// Mirrors backend/app/schemas/experiment.py field-for-field.

export interface ExperimentConfig {
  retrieval_top_k?: number;
  retrieval_min_score?: number;
  retrieval_mode?: "in_memory" | "pgvector";
  provider_mode?: "auto" | "mock" | "openai";
  llm_generation_model?: string;
  embedding_model?: string;
}

export interface ExperimentCreateRequest {
  name: string;
  description?: string | null;
  config?: ExperimentConfig;
  dataset_version?: string;
  split?: string | null;
}

export interface ExperimentRunRequest {
  category?: string | null;
  case_ids?: string[] | null;
  limit?: number | null;
}

export type ExperimentStatus = "pending" | "running" | "completed" | "failed";

export interface ExperimentSummary {
  id: string;
  name: string;
  description: string | null;
  config: ExperimentConfig;
  dataset_version: string;
  split: string | null;
  status: ExperimentStatus;
  batch_id: string | null;
  error: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface ExperimentRunResponse {
  experiment_id: string;
  batch_id: string;
  cases_run: number;
}

export interface ExperimentCompareRequest {
  baseline_experiment_id: string;
  candidate_experiment_id: string;
}

export interface MetricAggregateView {
  metric_name: string;
  metric_family: string;
  mean: number | null;
  computed_count: number;
  total_count: number;
}

export interface RegressionRuleView {
  rule: "absolute" | "relative" | "high_risk_category";
  metric_name: string;
  category: string | null;
  baseline_value: number | null;
  candidate_value: number | null;
  threshold_description: string;
  passed: boolean;
}

export interface ExperimentCompareResponse {
  baseline_experiment_id: string;
  candidate_experiment_id: string;
  dataset_version: string;
  split: string | null;
  baseline_overall: MetricAggregateView[];
  candidate_overall: MetricAggregateView[];
  baseline_by_category: Record<string, MetricAggregateView[]>;
  candidate_by_category: Record<string, MetricAggregateView[]>;
  blocked: boolean;
  gate_rules: RegressionRuleView[];
}
