import type { CsvReportType, PdfReportType } from "../types/api";
import { apiClient } from "./client";

export async function exportCsvReport(reportType: CsvReportType): Promise<Blob> {
  const res = await apiClient.get<Blob>(`/reports/export/${reportType}/`, {
    responseType: "blob",
  });
  return res.data instanceof Blob ? res.data : new Blob([res.data]);
}

export async function exportPdfReport(reportType: PdfReportType): Promise<Blob> {
  const res = await apiClient.get<Blob>(`/reports/pdf/${reportType}/`, {
    responseType: "blob",
  });
  return res.data instanceof Blob ? res.data : new Blob([res.data]);
}
