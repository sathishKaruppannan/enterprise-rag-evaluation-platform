import { useState } from "react";
import { useRagRequest, useRagRequests } from "../hooks/useRagRequests";
import { QueryState } from "../components/QueryState";
import { StatusBadge } from "../components/StatusBadge";

export function TraceExplorerPage() {
  const [selectedId, setSelectedId] = useState<string | undefined>(undefined);
  const requests = useRagRequests({ limit: 50 });
  const detail = useRagRequest(selectedId);

  return (
    <div>
      <h1>Trace Explorer</h1>
      <p className="muted">
        Reads <code>GET /api/v1/rag-requests</code> - every <code>/rag/ask</code> call's timing,
        tokens, estimated cost, and observability trace id, persisted at request time
        (Phase 4/ADR 0008).
      </p>

      <QueryState
        isLoading={requests.isLoading}
        isError={requests.isError}
        error={requests.error}
        isEmpty={(requests.data?.items ?? []).length === 0}
        emptyLabel="No requests yet - try the RAG Playground."
      >
        <table>
          <thead>
            <tr>
              <th>Question</th>
              <th>Status</th>
              <th>Retrieval</th>
              <th>Model</th>
              <th>Total ms</th>
              <th>Cost</th>
              <th>Trace</th>
              <th>When</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {(requests.data?.items ?? []).map((item) => (
              <tr key={item.id}>
                <td className="truncate">{item.question}</td>
                <td>
                  <StatusBadge status={item.status} />
                </td>
                <td>{item.retrieval_mode}</td>
                <td>{item.llm_model}</td>
                <td>{item.total_duration_ms.toFixed(1)}</td>
                <td>{item.estimated_cost_usd !== null ? `$${item.estimated_cost_usd.toFixed(5)}` : "n/a"}</td>
                <td>
                  {item.observability_provider}
                  {item.external_trace_id ? ` (${item.external_trace_id.slice(0, 8)})` : ""}
                </td>
                <td>{new Date(item.created_at).toLocaleTimeString()}</td>
                <td>
                  <button onClick={() => setSelectedId(item.id)}>Inspect</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </QueryState>

      {selectedId && (
        <div className="playground-result">
          <h2>Trace detail</h2>
          <QueryState isLoading={detail.isLoading} isError={detail.isError} error={detail.error}>
            {detail.data && (
              <>
                <p>
                  <strong>Question:</strong> {detail.data.question}
                </p>
                <p>
                  <strong>Answer:</strong> {detail.data.answer}
                </p>
                <ul>
                  <li>Retrieval: {detail.data.retrieval_duration_ms.toFixed(1)} ms</li>
                  <li>Generation: {detail.data.generation_duration_ms.toFixed(1)} ms</li>
                  <li>
                    Tokens: {detail.data.prompt_tokens ?? "n/a"} prompt /{" "}
                    {detail.data.completion_tokens ?? "n/a"} completion
                  </li>
                  <li>Retrieved documents: {detail.data.retrieved_document_ids.join(", ") || "none"}</li>
                  <li>Citation chunks: {detail.data.citation_chunk_ids.join(", ") || "none"}</li>
                  <li>
                    Reviewed:{" "}
                    {detail.data.reviewed_at
                      ? `${detail.data.reviewed_by} at ${new Date(detail.data.reviewed_at).toLocaleString()}`
                      : "not yet"}
                  </li>
                </ul>
              </>
            )}
          </QueryState>
        </div>
      )}
    </div>
  );
}
