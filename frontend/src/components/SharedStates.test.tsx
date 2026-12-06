import { render, screen } from "@testing-library/react";
import { Database } from "lucide-react";
import { describe, expect, it } from "vitest";
import { EmptyState } from "./EmptyState";
import { LoadingState } from "./LoadingState";

describe("LoadingState", () => {
  it("renders default 4 skeleton rows and supports custom row counts", () => {
    const { container, rerender } = render(<LoadingState />);
    expect(container.querySelectorAll(".animate-pulse")).toHaveLength(4);

    rerender(<LoadingState rows={6} />);
    expect(container.querySelectorAll(".animate-pulse")).toHaveLength(6);
  });
});

describe("EmptyState", () => {
  it("renders title and description", () => {
    render(
      <EmptyState
        icon={Database}
        title="No data sources"
        description="Connect a source to begin syncing."
      />
    );

    expect(screen.getByRole("heading", { name: "No data sources" })).toBeInTheDocument();
    expect(screen.getByText("Connect a source to begin syncing.")).toBeInTheDocument();
  });
});
