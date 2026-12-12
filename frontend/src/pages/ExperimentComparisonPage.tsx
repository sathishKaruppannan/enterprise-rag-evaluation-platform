import { useState, type FormEvent } from "react";
import {
  useCompareExperiments,
  useCreateExperiment,
  useExperiments,
  useRunExperiment,
} from "../hooks/useExperiments";
import { QueryState } from "../components/QueryState";
import { StatusBadge } from "../components/StatusBadge";
import type { ExperimentConfig } from "../types/experiments";

export function ExperimentComparisonPage() {
  const experiments = useExperiments();
  const createExperiment = useCreateExperiment();
  const runExperiment = useRunExperiment();
  const compareExperiments = useCompareExperiments();

  const [name, setName] = useState("");
  const [topK, setTopK] = useState("");
  const [baselineId, setBaselineId] = useState("");
  const [candidateId, setCandidateId] = useState("");

  function handleCreate(event: FormEvent) {
    event.preventDefault();
    if (!name.trim()) return;
    const config: ExperimentConfig = {};
    if (topK.trim()) config.retrieval_top_k = Number(topK);
    createExperiment.mutate(
      { name, config, dataset_version: "1.0" },
      { onSuccess: () => setName("") },
    );
  }

  function handleCompare(event: FormEvent) {
    event.preventDefault();
    if (!baselineId || !candidateId) return;
    compareExperiments.mutate({
      baseline_experiment_id: baselineId,
      candidate_experiment_id: candidateId,
    });
  }

  const report = compareExperiments.data;

  return (
    <div>
      <h1>Experiment Comparison</h1>
      <p className="muted">
        Create a named config override, run it against the golden dataset, then compare two
        completed experiments through the regression gate (<code>POST /experiments/compare</code>
        ) - absolute floors, relative regression vs. baseline, and per-category high-risk floors.
        See ADR 0010 for how these thresholds were calibrated.
      </p>

      <h2>Create an experiment</h2>
      <form onSubmit={handleCreate} className="inline-form">
        <input
          placeholder="Name, e.g. top_k=10"
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <input
          placeholder="retrieval_top_k override (optional)"
          value={topK}
          onChange={(event) => setTopK(event.target.value)}
          type="number"
        />
        <button type="submit" disabled={createExperiment.isPending || !name.trim()}>
          {createExperiment.isPending ? "Creating..." : "Create"}
        </button>
      </form>

      <h2>Experiments</h2>
      <QueryState
        isLoading={experiments.isLoading}
        isError={experiments.isError}
        error={experiments.error}
        isEmpty={(experiments.data ?? []).length === 0}
        emptyLabel="No experiments yet - create one above."
      >
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Config</th>
              <th>Status</th>
              <th>Batch</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {(experiments.data ?? []).map((experiment) => (
              <tr key={experiment.id}>
                <td>{experiment.name}</td>
                <td>
                  <code>{JSON.stringify(experiment.config)}</code>
                </td>
                <td>
                  <StatusBadge status={experiment.status} />
                  {experiment.error && (
                    <div className="error-text">{experiment.error}</div>
                  )}
                </td>
                <td>{experiment.batch_id ? experiment.batch_id.slice(0, 8) : "-"}</td>
                <td>
                  {experiment.status === "pending" && (
                    <button
                      onClick={() => runExperiment.mutate({ id: experiment.id })}
                      disabled={runExperiment.isPending}
                    >
                      Run
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </QueryState>

      <h2>Compare two experiments</h2>
      <form onSubmit={handleCompare} className="inline-form">
        <select value={baselineId} onChange={(event) => setBaselineId(event.target.value)}>
          <option value="">Baseline...</option>
          {(experiments.data ?? [])
            .filter((e) => e.status === "completed")
            .map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
        </select>
        <select value={candidateId} onChange={(event) => setCandidateId(event.target.value)}>
          <option value="">Candidate...</option>
          {(experiments.data ?? [])
            .filter((e) => e.status === "completed")
            .map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
        </select>
        <button type="submit" disabled={compareExperiments.isPending || !baselineId || !candidateId}>
          {compareExperiments.isPending ? "Comparing..." : "Compare"}
        </button>
      </form>

      {compareExperiments.isError && (
        <p className="error-text">
          {compareExperiments.error instanceof Error
            ? compareExperiments.error.message
            : "Comparison failed."}
        </p>
      )}

      {report && (
        <div className="playground-result">
          <h3>
            Gate result:{" "}
            <span className={report.blocked ? "error-text" : "ok-text"}>
              {report.blocked ? "BLOCKED" : "PASS"}
            </span>
          </h3>
          <table>
            <thead>
              <tr>
                <th>Rule</th>
                <th>Category</th>
                <th>Metric</th>
                <th>Candidate</th>
                <th>Baseline</th>
                <th>Threshold</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody>
              {report.gate_rules.map((rule, index) => (
                <tr key={index}>
                  <td>{rule.rule}</td>
                  <td>{rule.category ?? "-"}</td>
                  <td>{rule.metric_name}</td>
                  <td>{rule.candidate_value?.toFixed(3) ?? "n/a"}</td>
                  <td>{rule.baseline_value?.toFixed(3) ?? "n/a"}</td>
                  <td>{rule.threshold_description}</td>
                  <td className={rule.passed ? "ok-text" : "error-text"}>
                    {rule.passed ? "PASS" : "FAIL"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
