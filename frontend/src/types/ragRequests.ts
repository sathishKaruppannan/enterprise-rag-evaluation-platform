// Mirrors backend/app/schemas/rag_request.py field-for-field.

export interface RagRequestSummary {
  id: string;
  question: string;
  status: string;
  requires_human_review: boolean;
  reviewed_at: string | null;
  reviewed_by: string | null;
  llm_model: string;
  embedding_model: string;
  retrieval_mode: string;
  total_duration_ms: number;
  estimated_cost_usd: number | null;
  observability_provider: string;
  external_trace_id: string | null;
  created_at: string;
}

export interface RagRequestDetail extends RagRequestSummary {
  answer: string;
  retrieval_duration_ms: number;
  generation_duration_ms: number;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  retrieved_document_ids: string[];
  citation_chunk_ids: string[];
}

export interface RagRequestListResponse {
  total: number;
  items: RagRequestSummary[];
}

export interface RagRequestListParams {
  status?: string;
  requires_human_review?: boolean;
  unreviewed_only?: boolean;
  limit?: number;
  offset?: number;
}

export interface ReviewRequest {
  reviewed_by: string;
}
