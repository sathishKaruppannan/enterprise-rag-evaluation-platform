import { useState } from "react";
import { useRagRequests, useReviewRagRequest } from "../hooks/useRagRequests";
import { QueryState } from "../components/QueryState";
import { StatusBadge } from "../components/StatusBadge";

/**
 * `reviewed_by` is a free-text label, not a real authenticated user - full
 * identity/RBAC is Phase 8. Marking something reviewed here is an honest
 * "a human looked at this," nothing stronger.
 */
export function HumanReviewPage() {
  const [reviewerName, setReviewerName] = useState("");
  const queue = useRagRequests({ requires_human_review: true, unreviewed_only: true });
  const reviewRequest = useReviewRagRequest();

  function handleReview(id: string) {
    if (!reviewerName.trim()) return;
    reviewRequest.mutate({ id, payload: { reviewed_by: reviewerName.trim() } });
  }

  return (
    <div>
      <h1>Human Review</h1>
      <p className="muted">
        Requests where <code>requires_human_review=true</code> and <code>reviewed_at IS NULL</code>{" "}
        (<code>GET /api/v1/rag-requests?requires_human_review=true&unreviewed_only=true</code>).
        Marking something reviewed here only records who looked at it and when - there is no
        correctness-grading or correction workflow yet (full reviewer workflow is a later
        enhancement beyond this phase's scope).
      </p>

      <div className="toolbar">
        <label>
          Reviewer name:{" "}
          <input
            value={reviewerName}
            onChange={(event) => setReviewerName(event.target.value)}
            placeholder="e.g. jane.underwriter"
          />
        </label>
      </div>

      <QueryState
        isLoading={queue.isLoading}
        isError={queue.isError}
        error={queue.error}
        isEmpty={(queue.data?.items ?? []).length === 0}
        emptyLabel="Nothing needs review right now."
      >
        <table>
          <thead>
            <tr>
              <th>Question</th>
              <th>Status</th>
              <th>When</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {(queue.data?.items ?? []).map((item) => (
              <tr key={item.id}>
                <td className="truncate">{item.question}</td>
                <td>
                  <StatusBadge status={item.status} />
                </td>
                <td>{new Date(item.created_at).toLocaleString()}</td>
                <td>
                  <button
                    onClick={() => handleReview(item.id)}
                    disabled={reviewRequest.isPending || !reviewerName.trim()}
                  >
                    Mark reviewed
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </QueryState>
      {reviewRequest.isError && (
        <p className="error-text">
          {reviewRequest.error instanceof Error ? reviewRequest.error.message : "Review failed."}
        </p>
      )}
    </div>
  );
}
