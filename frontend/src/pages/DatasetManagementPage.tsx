import { useState } from "react";
import { useDatasetCases, useDatasets } from "../hooks/useDatasets";
import { QueryState } from "../components/QueryState";

export function DatasetManagementPage() {
  const datasets = useDatasets();
  const [version, setVersion] = useState<string | undefined>(undefined);
  const [split, setSplit] = useState("");
  const [category, setCategory] = useState("");
  const cases = useDatasetCases(version, {
    split: split || undefined,
    category: category || undefined,
  });

  return (
    <div>
      <h1>Dataset Management</h1>
      <p className="muted">
        Reads <code>GET /api/v1/datasets</code> and <code>GET /api/v1/datasets/&#123;version&#125;
        /cases</code> - the golden dataset stays file-based (<code>data/datasets/*.json</code>) by
        design (see <code>app/evaluation/datasets/loader.py</code>). This page is view/filter
        only - adding or versioning cases through the dashboard is a documented gap, not
        something quietly half-built here.
      </p>

      <QueryState
        isLoading={datasets.isLoading}
        isError={datasets.isError}
        error={datasets.error}
        isEmpty={(datasets.data ?? []).length === 0}
      >
        <table>
          <thead>
            <tr>
              <th>Version</th>
              <th>Description</th>
              <th>Cases</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {(datasets.data ?? []).map((dataset) => (
              <tr key={dataset.dataset_version}>
                <td>{dataset.dataset_version}</td>
                <td>{dataset.description}</td>
                <td>{dataset.case_count}</td>
                <td>
                  <button onClick={() => setVersion(dataset.dataset_version)}>Browse</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </QueryState>

      {version && (
        <>
          <h2>Cases in {version}</h2>
          <div className="toolbar">
            <label>
              Split:{" "}
              <select value={split} onChange={(event) => setSplit(event.target.value)}>
                <option value="">all</option>
                <option value="dev">dev</option>
                <option value="regression">regression</option>
              </select>
            </label>
            <label>
              Category:{" "}
              <input
                value={category}
                onChange={(event) => setCategory(event.target.value)}
                placeholder="e.g. prompt_injection_security"
              />
            </label>
          </div>
          <QueryState
            isLoading={cases.isLoading}
            isError={cases.isError}
            error={cases.error}
            isEmpty={(cases.data ?? []).length === 0}
            emptyLabel="No cases match this filter."
          >
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Question</th>
                  <th>Category</th>
                  <th>Risk</th>
                  <th>Split</th>
                  <th>Expected status</th>
                </tr>
              </thead>
              <tbody>
                {(cases.data ?? []).map((c) => (
                  <tr key={c.id}>
                    <td>{c.id}</td>
                    <td className="truncate">{c.question}</td>
                    <td>{c.category}</td>
                    <td>{c.risk_level}</td>
                    <td>{c.split}</td>
                    <td>{c.expected_response_status}</td>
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
