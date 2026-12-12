import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getRagRequest, listRagRequests, reviewRagRequest } from "../api/ragRequestsApi";
import type { RagRequestListParams, ReviewRequest } from "../types/ragRequests";

export function useRagRequests(params: RagRequestListParams = {}) {
  return useQuery({
    queryKey: ["rag-requests", params],
    queryFn: () => listRagRequests(params),
  });
}

export function useRagRequest(id: string | undefined) {
  return useQuery({
    queryKey: ["rag-requests", id],
    queryFn: () => getRagRequest(id as string),
    enabled: id !== undefined,
  });
}

export function useReviewRagRequest() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: ReviewRequest }) =>
      reviewRagRequest(id, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["rag-requests"] });
    },
  });
}
