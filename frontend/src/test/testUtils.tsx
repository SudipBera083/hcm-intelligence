import type { ReactElement } from "react";
import { render, type RenderOptions } from "@testing-library/react";
import { AuthProvider } from "../context/AuthContext";
import { ThemeProvider } from "../context/ThemeContext";
import { ToastProvider } from "../context/ToastContext";
import type { DataSource, EmployeeRecord, User } from "../types/api";

export const mockUser: User = {
  id: "user-1",
  username: "alex.admin",
  email: "alex@example.test",
  first_name: "Alex",
  last_name: "Morgan",
  role: "ADMIN",
  job_title: "Principal Engineer",
  organization: {
    id: "org-1",
    name: "Acme HR Tech",
    slug: "acme-hr-tech",
    industry: "HR Technology",
    plan_tier: "ENTERPRISE",
  },
};

export const mockDataSource: DataSource = {
  id: "ds-1",
  name: "Workday Production",
  source_type: "MOCK_HRIS",
  base_url: "https://api.workday.example.test",
  auth_type: "NONE",
  credential_env_prefix: "WORKDAY_PROD",
  config_json: {},
  connection_status: "CONNECTED",
  last_synced_at: "2026-12-05T10:00:00Z",
  is_active: true,
  employee_count: 10,
  created_at: "2026-12-01T08:00:00Z",
};

export const mockEmployee: EmployeeRecord = {
  id: "emp-1",
  data_source: "ds-1",
  data_source_name: "Workday Production",
  data_source_type: "MOCK_HRIS",
  external_record_id: "WD-1001",
  employee_number: "EMP-1001",
  first_name: "Maya",
  last_name: "Lin",
  full_name: "Maya Lin",
  email: "maya.lin@example.test",
  employment_status: "ACTIVE",
  department: "Engineering",
  hire_date: "2022-03-14",
  effective_date: "2024-01-01",
  salary_amount: "145000.00",
  salary_currency: "USD",
  open_validation_issues: 0,
  synced_at: "2026-12-05T10:00:00Z",
};

export function renderWithProviders(
  ui: ReactElement,
  options?: Omit<RenderOptions, "wrapper">
) {
  function Wrapper({ children }: { children: React.ReactNode }) {
    return (
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>{children}</AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    );
  }
  return render(ui, { wrapper: Wrapper, ...options });
}
