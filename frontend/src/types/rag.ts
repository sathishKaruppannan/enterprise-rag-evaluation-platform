// Mirrors backend/app/schemas/rag.py field-for-field.

export type ResponseStatus =
  | "answered"
  | "insufficient_evidence"
  | "conflicting_evidence"
  | "human_review_required"
  | "rejected"
  | "error";

export interface Citation {
  document_id: string;
  chunk_id: string;
  policy_version: string;
  source: string;
}

export interface RetrievedChunkView {
  document_id: string;
  chunk_id: string;
  rank: number;
  score: number;
  source: string;
}

export interface RagAskRequest {
  question: string;
}

export interface RagAskResponse {
  request_id: string;
  answer: string;
  citations: Citation[];
  status: ResponseStatus;
  requires_human_review: boolean;
  review_reason: string | null;
  retrieved_chunks: RetrievedChunkView[];
  prompt_tokens: number | null;
  completion_tokens: number | null;
}
