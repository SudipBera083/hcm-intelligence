import "@testing-library/jest-dom/vitest";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import App from "./App";

describe("HCM Intelligence App", () => {
  it("renders sign in screen when unauthenticated", () => {
    render(<App />);
    expect(screen.getByText("HCM Intelligence")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /sign in/i })).toBeInTheDocument();
  });
});
