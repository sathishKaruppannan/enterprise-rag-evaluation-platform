import { Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { OverviewPage } from "./pages/OverviewPage";
import { PlaygroundPage } from "./pages/PlaygroundPage";
import { EvaluationResultsPage } from "./pages/EvaluationResultsPage";
import { ExperimentComparisonPage } from "./pages/ExperimentComparisonPage";
import { TraceExplorerPage } from "./pages/TraceExplorerPage";
import { DatasetManagementPage } from "./pages/DatasetManagementPage";
import { HumanReviewPage } from "./pages/HumanReviewPage";

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<OverviewPage />} />
        <Route path="playground" element={<PlaygroundPage />} />
        <Route path="evaluations" element={<EvaluationResultsPage />} />
        <Route path="experiments" element={<ExperimentComparisonPage />} />
        <Route path="traces" element={<TraceExplorerPage />} />
        <Route path="datasets" element={<DatasetManagementPage />} />
        <Route path="review" element={<HumanReviewPage />} />
      </Route>
    </Routes>
  );
}
