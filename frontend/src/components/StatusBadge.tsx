const STATUS_COLORS: Record<string, string> = {
  answered: "#1b7f3a",
  insufficient_evidence: "#9a6b00",
  conflicting_evidence: "#9a6b00",
  human_review_required: "#b03a2e",
  rejected: "#b03a2e",
  error: "#b03a2e",
  completed: "#1b7f3a",
  failed: "#b03a2e",
  pending: "#5a5a5a",
  running: "#1a5fb4",
  computed: "#1b7f3a",
  not_applicable: "#5a5a5a",
  skipped_no_credentials: "#9a6b00",
};

export function StatusBadge({ status }: { status: string }) {
  const color = STATUS_COLORS[status] ?? "#5a5a5a";
  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 8px",
        borderRadius: 999,
        fontSize: "0.8rem",
        fontWeight: 600,
        color: "#fff",
        backgroundColor: color,
        whiteSpace: "nowrap",
      }}
    >
      {status.replaceAll("_", " ")}
    </span>
  );
}
