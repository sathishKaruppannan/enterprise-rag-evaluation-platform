import { NavLink, Outlet } from "react-router-dom";

const NAV_ITEMS = [
  { to: "/", label: "Overview", end: true },
  { to: "/playground", label: "RAG Playground" },
  { to: "/evaluations", label: "Evaluation Results" },
  { to: "/experiments", label: "Experiment Comparison" },
  { to: "/traces", label: "Trace Explorer" },
  { to: "/datasets", label: "Dataset Management" },
  { to: "/review", label: "Human Review" },
];

export function Layout() {
  return (
    <div className="app-shell">
      <nav className="sidebar">
        <div className="sidebar-title">RAG Eval Platform</div>
        <ul>
          {NAV_ITEMS.map((item) => (
            <li key={item.to}>
              <NavLink to={item.to} end={item.end} className={({ isActive }) => (isActive ? "active" : "")}>
                {item.label}
              </NavLink>
            </li>
          ))}
        </ul>
        <div className="sidebar-footer">
          All data below is read from the live backend API - no hardcoded
          demo numbers.
        </div>
      </nav>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}
