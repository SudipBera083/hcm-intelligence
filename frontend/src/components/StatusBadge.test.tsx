import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StatusBadge } from "./StatusBadge";

describe("StatusBadge", () => {
  it("formats underscores as spaces and applies status-specific styles", () => {
    render(<StatusBadge status="AI_DISABLED" />);
    const badge = screen.getByText("AI DISABLED");
    expect(badge).toBeInTheDocument();
    expect(badge.className).toContain("bg-slate-100");
  });

  it("renders emerald, rose, amber, and fallback styles for statuses", () => {
    const { rerender } = render(<StatusBadge status="CONNECTED" />);
    expect(screen.getByText("CONNECTED").className).toContain("text-emerald-700");

    rerender(<StatusBadge status="FAILED" />);
    expect(screen.getByText("FAILED").className).toContain("text-rose-700");

    rerender(<StatusBadge status="OPEN" />);
    expect(screen.getByText("OPEN").className).toContain("text-amber-700");

    rerender(<StatusBadge status="CUSTOM_UNKNOWN" />);
    expect(screen.getByText("CUSTOM UNKNOWN").className).toContain("text-slate-700");
  });
});
