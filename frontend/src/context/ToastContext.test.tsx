import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider, useToast } from "./ToastContext";

function ToastHarness() {
  const { addToast } = useToast();
  return (
    <div>
      <button onClick={() => addToast("Sync completed", "success")}>Success</button>
      <button onClick={() => addToast("Sync failed", "error")}>Error</button>
      <button onClick={() => addToast("Background job queued", "info")}>Info</button>
    </div>
  );
}

describe("ToastContext", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("displays multiple success, error, and info notifications", () => {
    render(
      <ToastProvider>
        <ToastHarness />
      </ToastProvider>
    );

    fireEvent.click(screen.getByRole("button", { name: "Success" }));
    fireEvent.click(screen.getByRole("button", { name: "Error" }));
    fireEvent.click(screen.getByRole("button", { name: "Info" }));

    expect(screen.getByText("Sync completed")).toBeInTheDocument();
    expect(screen.getByText("Sync failed")).toBeInTheDocument();
    expect(screen.getByText("Background job queued")).toBeInTheDocument();
  });

  it("dismisses a specific notification when its close button is clicked", () => {
    render(
      <ToastProvider>
        <ToastHarness />
      </ToastProvider>
    );

    fireEvent.click(screen.getByRole("button", { name: "Success" }));
    fireEvent.click(screen.getByRole("button", { name: "Error" }));

    const successToast = screen.getByText("Sync completed").closest("div");
    const closeBtn = successToast?.querySelector("button");
    expect(closeBtn).not.toBeNull();
    if (closeBtn) {
      fireEvent.click(closeBtn);
    }

    expect(screen.queryByText("Sync completed")).not.toBeInTheDocument();
    expect(screen.getByText("Sync failed")).toBeInTheDocument();
  });

  it("auto-dismisses notifications after 4000ms", () => {
    vi.useFakeTimers();
    render(
      <ToastProvider>
        <ToastHarness />
      </ToastProvider>
    );

    fireEvent.click(screen.getByRole("button", { name: "Success" }));
    expect(screen.getByText("Sync completed")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(4000);
    });

    expect(screen.queryByText("Sync completed")).not.toBeInTheDocument();
  });
});
