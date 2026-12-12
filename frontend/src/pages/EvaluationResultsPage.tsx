import { useState } from "react";
import { useEvaluationBatches, useEvaluationResults, useRunEvaluation } from "../hooks/useEvaluations";
import { QueryState } from "../components/QueryState";
import { StatusBadge } from "../components/StatusBadge";

export function EvaluationResultsPage() {
  const [split, setSplit] = useState("dev");
  const [selectedBatchId, setSelectedBatchId] = useState<string | undefined>(undefined);
  const batches = useEvaluationBatches();
  const results = useEvaluationResults(selectedBatchId);
  const runEvaluation = useRunEvaluation();

  function handleRun() {
    runEvaluation.mutate(
      { split },
      {
        onSuccess: (data) => setSelectedBatchId(data.batch_id),
      },
    );
  }

  return (
    <div>
      <h1>Evaluation Results</h1>
      <p className="muted">
        Reads <code>GET /api/v1/evaluations</code> (batch list) and{" "}
        <code>GET /api/v1/evaluations/&#123;batch_id&#125;/results</code> (per-case scores) - the
        same persisted <code>evaluation_runs</code>/<code>evaluation_scores</code> rows Phase 3
        built.
      </p>

      <div className="toolbar">
        <label>
          Split:{" "}
          <select value={split} onChange={(event) => setSplit(event.target.value)}>
            <option value="dev">dev</option>
            <option value="regression">regression</option>
          </select>
        </label>
        <button onClick={handleRun} disabled={runEvaluation.isPending}>
          {runEvaluation.isPending ? "Running..." : "Run evaluation batch"}
        </button>
        {runEvaluation.isError && (
          <span className="error-text">
            {runEvaluation.error instanceof Error ? runEvaluation.error.message : "Run failed."}
          </span>
        )}
      </div>

      <h2>Batches</h2>
      <QueryState
        isLoading={batches.isLoading}
        isError={batches.isError}
        error={batches.error}
        isEmpty={(batches.data ?? []).length === 0}
        emptyLabel="No evaluation batches yet - run one above."
      >
        <table>
          <thead>
            <tr>
              <th>Batch</th>
              <th>Dataset</th>
              <th>Cases run</th>
              <th>Started</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {(batches.data ?? []).map((batch) => (
              <tr key={batch.batch_id}>
                <td>
                  <code>{batch.batch_id.slice(0, 8)}</code>
                </td>
                <td>{batch.dataset_version}</td>
                <td>{batch.cases_run}</td>
                <td>{new Date(batch.started_at).toLocaleString()}</td>
                <td>
                  <button onClick={() => setSelectedBatchId(batch.batch_id)}>View</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </QueryState>

      {selectedBatchId && (
        <>
          <h2>Results for batch {selectedBatchId.slice(0, 8)}</h2>
          <QueryState
            isLoading={results.isLoading}
            isError={results.isError}
            error={results.error}
            isEmpty={(results.data ?? []).length === 0}
          >
            <table>
              <thead>
                <tr>
                  <th>Case</th>
                  <th>Category</th>
                  <th>Status</th>
                  <th>Expected</th>
                  <th>Key metrics</th>
                </tr>
              </thead>
              <tbody>
                {(results.data ?? []).map((run) => (
                  <tr key={run.run_id}>
                    <td>{run.case_id}</td>
                    <td>{run.category}</td>
                    <td>
                      <StatusBadge status={run.response_status} />
                    </td>
                    <td>{run.expected_response_status ?? "n/a"}</td>
                    <td>
                      {run.scores
                        .filter((s) => s.status === "computed")
                        .map((s) => `${s.metric_name}=${s.value?.toFixed(2)}`)
                        .join(", ") || "none computed"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </QueryState>
        </>
      )}
    </div>
  );
}
