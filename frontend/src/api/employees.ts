import type {
  EmployeeDetail,
  EmployeeListParams,
  EmployeeRecord,
  PaginatedResponse,
} from "../types/api";
import { apiClient } from "./client";

export async function listEmployees(
  params: EmployeeListParams,
  signal?: AbortSignal
): Promise<PaginatedResponse<EmployeeRecord>> {
  const res = await apiClient.get<PaginatedResponse<EmployeeRecord>>("/employees/", {
    params,
    ...(signal ? { signal } : {}),
  });
  return res.data;
}

export async function getEmployeeDetail(
  id: string,
  signal?: AbortSignal
): Promise<EmployeeDetail> {
  const res = signal
    ? await apiClient.get<EmployeeDetail>(`/employees/${id}/`, { signal })
    : await apiClient.get<EmployeeDetail>(`/employees/${id}/`);
  return res.data;
}
