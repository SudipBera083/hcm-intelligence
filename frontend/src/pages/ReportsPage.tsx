import { useState } from "react";
import { Download, FileText } from "lucide-react";
import { exportCsvReport, exportPdfReport } from "../api/reports";
import { useToast } from "../context/ToastContext";
import type { CsvReportType, PdfReportType } from "../types/api";

interface ReportConfig {
  csvKey: CsvReportType | null;
  pdfKey: PdfReportType;
  title: string;
  description: string;
}

export function ReportsPage() {
  const { addToast } = useToast();
  const [downloading, setDownloading] = useState<string | null>(null);

  const reports: ReportConfig[] = [
    {
      csvKey: "employees",
      pdfKey: "executive-quality",
      title: "Executive Data Quality & Employee Export",
      description: "Normalized employee records (CSV) and Executive Data Quality summary (PDF).",
    },
    {
      csvKey: "validations",
      pdfKey: "validation",
      title: "Validation Audit Report",
      description: "Detailed rule-by-rule violation report across all connected HRIS sources.",
    },
    {
      csvKey: "reconciliations",
      pdfKey: "reconciliation",
      title: "Cross-System Reconciliation Report",
      description: "Side-by-side field, status, salary, and effective-date discrepancies.",
    },
    {
      csvKey: "executions",
      pdfKey: "integration-health",
      title: "Integration Health & Executions Report",
      description: "Execution latency, status, processed/failed counts, and retry history.",
    },
    {
      csvKey: null,
      pdfKey: "ai-investigation",
      title: "AI Investigation Report",
      description: "Root-cause investigation summary, severity, confidence, and evidence references.",
    },
  ];

  const triggerBlobDownload = (blob: Blob, filename: string) => {
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.setAttribute("download", filename);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
    addToast(`Exported ${filename}`, "success");
  };

  const handleCsvDownload = async (csvKey: CsvReportType) => {
    const key = `csv-${csvKey}`;
    setDownloading(key);
    try {
      const blob = await exportCsvReport(csvKey);
      triggerBlobDownload(blob, `${csvKey}_report.csv`);
    } catch {
      addToast("Failed to export report.", "error");
    } finally {
      setDownloading(null);
    }
  };

  const handlePdfDownload = async (pdfKey: PdfReportType) => {
    const key = `pdf-${pdfKey}`;
    setDownloading(key);
    try {
      const blob = await exportPdfReport(pdfKey);
      triggerBlobDownload(blob, `${pdfKey}_report.pdf`);
    } catch {
      addToast("Failed to export report.", "error");
    } finally {
      setDownloading(null);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {reports.map((rep) => (
        <div
          key={rep.title}
          className="flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="flex items-start gap-3">
            <div className="rounded-lg bg-indigo-50 p-2 text-indigo-600 dark:bg-indigo-950/60 dark:text-indigo-400">
              <FileText className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                {rep.title}
              </h3>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                {rep.description}
              </p>
            </div>
          </div>
          <div className="mt-4 flex justify-end gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
            {rep.csvKey && (
              <button
                onClick={() => handleCsvDownload(rep.csvKey!)}
                disabled={downloading === `csv-${rep.csvKey}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                <Download className="h-3.5 w-3.5" />
                {downloading === `csv-${rep.csvKey}` ? "Exporting..." : "Export CSV"}
              </button>
            )}
            <button
              onClick={() => handlePdfDownload(rep.pdfKey)}
              disabled={downloading === `pdf-${rep.pdfKey}`}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              <Download className="h-3.5 w-3.5" />
              {downloading === `pdf-${rep.pdfKey}` ? "Generating..." : "Export PDF"}
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
