import { apiPost } from "./client";
import type { RagAskRequest, RagAskResponse } from "../types/rag";

export function askQuestion(payload: RagAskRequest): Promise<RagAskResponse> {
  return apiPost<RagAskResponse>("/rag/ask", payload);
}
