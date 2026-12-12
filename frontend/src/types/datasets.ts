// Mirrors backend/app/schemas/dataset.py field-for-field.

export interface DatasetVersionSummary {
  dataset_version: string;
  description: string;
  case_count: number;
}

export interface EvaluationCaseView {
  id: string;
  question: string;
  reference_answer: string;
  expected_document_ids: string[];
  expected_chunk_ids: string[];
  required_claims: string[];
  forbidden_claims: string[];
  category: string;
  difficulty: string;
  risk_level: string;
  expected_response_status: string;
  policy_as_of_date: string;
  dataset_version: string;
  split: string;
  notes: string | null;
}
