import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { LandingPage } from "./LandingPage";

describe("LandingPage", () => {
  it("renders product positioning, capabilities, screenshots, limitations, and GitHub link", () => {
    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );

    expect(
      screen.getByText(/Not an HRMS or Payroll Replacement/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/HR Data Normalization/i)
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Two-Tier Reconciliation" })
    ).toBeInTheDocument();
    expect(
      screen.getByText(/ORACLE_HCM_ALLOW_LIVE=false/i)
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /GitHub/i })
    ).toHaveAttribute(
      "href",
      "https://github.com/SudipBera083/hcm-intelligence"
    );

    const reconButton = screen.getByRole("button", { name: "Reconciliation" });
    fireEvent.click(reconButton);
    expect(
      screen.getByAltText("Reconciliation")
    ).toHaveAttribute("src", "/screenshots/reconciliation-results.png");
  });
});
