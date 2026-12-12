import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { StatusBadge } from "../src/components/StatusBadge";

describe("StatusBadge", () => {
  it("renders the status text with underscores turned into spaces", () => {
    render(<StatusBadge status="insufficient_evidence" />);
    expect(screen.getByText("insufficient evidence")).toBeInTheDocument();
  });

  it("renders an unknown status instead of crashing", () => {
    render(<StatusBadge status="some_new_status" />);
    expect(screen.getByText("some new status")).toBeInTheDocument();
  });
});
