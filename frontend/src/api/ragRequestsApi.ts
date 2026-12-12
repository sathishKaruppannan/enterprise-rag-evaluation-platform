import { apiGet, apiPost } from "./client";
import type {
  RagRequestDetail,
  RagRequestListParams,
  RagRequestListResponse,
  ReviewRequest,
} from "../types/ragRequests";

export function listRagRequests(params: RagRequestListParams = {}): Promise<RagRequestListResponse> {
  return apiGet<RagRequestListResponse>("/rag-requests", { ...params });
}

export function getRagRequest(id: string): Promise<RagRequestDetail> {
  return apiGet<RagRequestDetail>(`/rag-requests/${id}`);
}

export function reviewRagRequest(id: string, payload: ReviewRequest): Promise<RagRequestDetail> {
  return apiPost<RagRequestDetail>(`/rag-requests/${id}/review`, payload);
}
