import { Link } from "react-router-dom";
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useRagRequests } from "../hooks/useRagRequests";
import { useEvaluationBatches } from "../hooks/useEvaluations";
import { useExperiments } from "../hooks/useExperiments";
import { QueryState } from "../components/QueryState";

const RECENT_LIMIT = 50;

export function OverviewPage() {
  const recentRequests = useRagRequests({ limit: RECENT_LIMIT });
  const needsReview = useRagRequests({ requires_human_review: true, unreviewed_only: true });
  const batches = useEvaluationBatches();
  const experiments = useExperiments();

  const items = recentRequests.data?.items ?? [];
  const requestsWithCost = items.filter((item) => item.estimated_cost_usd !== null);
  const avgDurationMs = items.length
    ? items.reduce((sum, item) => sum + item.total_duration_ms, 0) / items.length
    : null;
  const avgCostUsd = requestsWithCost.length
    ? requestsWithCost.reduce((sum, item) => sum + (item.estimated_cost_usd ?? 0), 0) /
      requestsWithCost.length
    : null;

  const chartData = [...items]
    .reverse()
    .map((item, index) => ({ index, duration_ms: item.total_duration_ms }));

  return (
    <div>
      <h1>Overview</h1>
      <p className="muted">
        Every number below is read live from the backend API (<code>/rag-requests</code>,{" "}
        <code>/evaluations</code>, <code>/experiments</code>) - nothing here is seeded or
        hardcoded. Request-volume figures are computed over the {RECENT_LIMIT} most recent
        requests, not a true all-time aggregate (no dedicated stats endpoint exists yet).
      </p>

      <div className="card-grid">
        <SummaryCard
          label={`Requests (last ${RECENT_LIMIT})`}
          value={recentRequests.data?.total ?? "..."}
        />
        <SummaryCard
          label="Avg. total duration"
          value={avgDurationMs !== null ? `${avgDurationMs.toFixed(1)} ms` : "n/a"}
        />
        <SummaryCard
          label="Avg. estimated cost"
          value={avgCostUsd !== null ? `$${avgCostUsd.toFixed(5)}` : "n/a (mock providers)"}
        />
        <SummaryCard
          label="Needing human review"
          value={needsReview.data?.total ?? "..."}
          link="/review"
        />
        <SummaryCard
          label="Evaluation batches"
          value={batches.data?.length ?? "..."}
          link="/evaluations"
        />
        <SummaryCard
          label="Experiments"
          value={experiments.data?.length ?? "..."}
          link="/experiments"
        />
      </div>

      <h2>Recent request duration (ms)</h2>
      <QueryState
        isLoading={recentRequests.isLoading}
        isError={recentRequests.isError}
        error={recentRequests.error}
        isEmpty={chartData.length === 0}
        emptyLabel="No /rag/ask requests have been made yet - try the RAG Playground."
      >
        <div style={{ width: "100%", height: 220 }}>
          <ResponsiveContainer>
            <LineChart data={chartData}>
              <XAxis dataKey="index" tick={false} label={{ value: "oldest -> newest", position: "insideBottom", offset: -2 }} />
              <YAxis unit="ms" width={60} />
              <Tooltip
                formatter={(value) => [`${Number(value).toFixed(1)} ms`, "duration"]}
              />
              <Line type="monotone" dataKey="duration_ms" stroke="#1a5fb4" dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </QueryState>
    </div>
  );
}

function SummaryCard({
  label,
  value,
  link,
}: {
  label: string;
  value: string | number;
  link?: string;
}) {
  const content = (
    <div className="card">
      <div className="card-value">{value}</div>
      <div className="card-label">{label}</div>
    </div>
  );
  return link ? (
    <Link to={link} style={{ textDecoration: "none", color: "inherit" }}>
      {content}
    </Link>
  ) : (
    content
  );
}
