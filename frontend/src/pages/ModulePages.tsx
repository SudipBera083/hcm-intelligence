import React, { useEffect, useState } from "react";
import {
  Activity,
  Bot,
  Download,
  FileText,
  GitCompare,
  Play,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { apiClient } from "../api/client";
import { EmptyState } from "../components/EmptyState";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";
import type {
  AIInvestigationItem,
  DataSource,
  IntegrationExecutionItem,
  PaginatedResponse,
  ReconciliationResultItem,
  ValidationResultItem,
} from "../types/api";

export function ValidationPage() {
  const { addToast } = useToast();
  const [items, setItems] = useState<ValidationResultItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [scanning, setScanning] = useState(false);

  const load = () => {
    setLoading(true);
    apiClient
      .get<PaginatedResponse<ValidationResultItem>>("/validation-results/")
      .then((res) => setItems(res.data.results))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleRunScan = async () => {
    setScanning(true);
    try {
      const res = await apiClient.post<{
        records_scanned: number;
        failures_found: number;
      }>("/validation-rules/run-scan/", {});
      addToast(
        `Scanned ${res.data.records_scanned} records: ${res.data.failures_found} violations found.`,
        "info"
      );
      load();
    } catch {
      addToast("Validation scan failed.", "error");
    } finally {
      setScanning(false);
    }
  };

  const handleUpdateStatus = async (
    id: string,
    nextStatus: "ACKNOWLEDGED" | "RESOLVED"
  ) => {
    try {
      await apiClient.patch(`/validation-results/${id}/`, { status: nextStatus });
      addToast(`Marked as ${nextStatus}.`, "success");
      load();
    } catch {
      addToast("Failed to update status.", "error");
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Execute configurable data quality rules across all connected HRIS employee and assignment records.
        </p>
        <button
          onClick={handleRunScan}
          disabled={scanning}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          <Play className="h-3.5 w-3.5" />
          {scanning ? "Scanning..." : "Run Validation Scan"}
        </button>
      </div>

      {loading ? (
        <LoadingState rows={5} />
      ) : items.length === 0 ? (
        <EmptyState
          icon={ShieldCheck}
          title="No validation failures"
          description="All records currently pass configured data quality rules."
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-3">Employee ID</th>
                  <th className="px-4 py-3">Rule</th>
                  <th className="px-4 py-3">Severity</th>
                  <th className="px-4 py-3">Description</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {items.map((v) => (
                  <tr key={v.id}>
                    <td className="px-4 py-3 font-mono text-xs font-medium">
                      {v.employee_identifier}
                    </td>
                    <td className="px-4 py-3 text-xs font-medium">
                      {v.rule_code} • {v.rule_name}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={v.severity} />
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 dark:text-slate-300">
                      {v.error_description}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">
                      {v.data_source_name}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={v.status} />
                    </td>
                    <td className="px-4 py-3">
                      {v.status === "OPEN" && (
                        <div className="flex gap-1.5">
                          <button
                            onClick={() => handleUpdateStatus(v.id, "ACKNOWLEDGED")}
                            className="rounded border border-slate-200 px-2 py-0.5 text-[11px] font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                          >
                            Ack
                          </button>
                          <button
                            onClick={() => handleUpdateStatus(v.id, "RESOLVED")}
                            className="rounded border border-emerald-200 px-2 py-0.5 text-[11px] font-medium text-emerald-700 hover:bg-emerald-50 dark:border-emerald-800 dark:text-emerald-400"
                          >
                            Resolve
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

export function ReconciliationPage() {
  const { addToast } = useToast();
  const [items, setItems] = useState<ReconciliationResultItem[]>([]);
  const [sources, setSources] = useState<DataSource[]>([]);
  const [sourceA, setSourceA] = useState("");
  const [sourceB, setSourceB] = useState("");
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    apiClient
      .get<PaginatedResponse<ReconciliationResultItem>>("/reconciliation-results/")
      .then((res) => setItems(res.data.results))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    apiClient
      .get<PaginatedResponse<DataSource>>("/data-sources/")
      .then((res) => {
        setSources(res.data.results);
        if (res.data.results.length >= 2) {
          setSourceA(res.data.results[0].id);
          setSourceB(res.data.results[1].id);
        }
      })
      .catch(() => {});
  }, []);

  const handleRunReconciliation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sourceA || !sourceB || sourceA === sourceB) {
      addToast("Select two different data sources to reconcile.", "error");
      return;
    }
    setRunning(true);
    try {
      const res = await apiClient.post<{
        total_compared: number;
        mismatch_count: number;
      }>("/reconciliation-jobs/run/", {
        source_a: sourceA,
        source_b: sourceB,
      });
      addToast(
        `Reconciliation completed: ${res.data.total_compared} compared, ${res.data.mismatch_count} mismatched records.`,
        "success"
      );
      load();
    } catch {
      addToast("Reconciliation job failed.", "error");
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-4">
      <form
        onSubmit={handleRunReconciliation}
        className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
      >
        <select
          value={sourceA}
          onChange={(e) => setSourceA(e.target.value)}
          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="">Select Source A</option>
          {sources.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        <span className="text-xs font-medium text-slate-400">vs</span>
        <select
          value={sourceB}
          onChange={(e) => setSourceB(e.target.value)}
          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="">Select Source B</option>
          {sources.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        <button
          type="submit"
          disabled={running}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          <Play className="h-3.5 w-3.5" />
          {running ? "Reconciling..." : "Run Reconciliation"}
        </button>
      </form>

      {loading ? (
        <LoadingState rows={5} />
      ) : items.length === 0 ? (
        <EmptyState
          icon={GitCompare}
          title="No reconciliation mismatches"
          description="Cross-system records are aligned."
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-3">Employee ID</th>
                  <th className="px-4 py-3">Mismatch Type</th>
                  <th className="px-4 py-3">Field</th>
                  <th className="px-4 py-3">Source A</th>
                  <th className="px-4 py-3">Source B</th>
                  <th className="px-4 py-3">Severity</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {items.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-3 font-mono text-xs font-medium">
                      {r.employee_identifier}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={r.mismatch_type} />
                    </td>
                    <td className="px-4 py-3 font-mono text-xs">{r.field_name}</td>
                    <td className="px-4 py-3 text-xs text-slate-600 dark:text-slate-300">
                      {r.source_a_value || "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 dark:text-slate-300">
                      {r.source_b_value || "—"}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={r.severity} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

export function AIInvestigationPage() {
  const { addToast } = useToast();
  const [items, setItems] = useState<AIInvestigationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [title, setTitle] = useState("");
  const [targetId, setTargetId] = useState("");
  const [promptSummary, setPromptSummary] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const load = () => {
    setLoading(true);
    apiClient
      .get<PaginatedResponse<AIInvestigationItem>>("/investigations/")
      .then((res) => setItems(res.data.results))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleInvestigate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await apiClient.post<AIInvestigationItem>("/investigations/", {
        title,
        target_id: targetId,
        prompt_summary: promptSummary,
        target_type: targetId ? "RECONCILIATION_RESULT" : "GENERAL",
      });
      addToast(
        res.data.status === "AI_DISABLED"
          ? "Deterministic evidence analysis completed (Gemini API key not configured)."
          : "AI investigation completed.",
        "info"
      );
      setTitle("");
      setTargetId("");
      setPromptSummary("");
      load();
    } catch {
      addToast("Failed to run investigation.", "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <form
        onSubmit={handleInvestigate}
        className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="flex items-center gap-2 text-sm font-semibold">
          <Bot className="h-4 w-4 text-indigo-600" />
          New Read-Only AI Investigation
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <input
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Investigation title (e.g., Salary mismatch for EMP-1002)"
            className="sm:col-span-2 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            type="text"
            value={targetId}
            onChange={(e) => setTargetId(e.target.value)}
            placeholder="Employee ID (e.g., EMP-1011)"
            className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
        </div>
        <textarea
          rows={2}
          required
          value={promptSummary}
          onChange={(e) => setPromptSummary(e.target.value)}
          placeholder="Describe the validation failure or integration discrepancy..."
          className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
        />
        <button
          type="submit"
          disabled={submitting}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {submitting ? "Analyzing..." : "Run Investigation"}
        </button>
      </form>

      {loading ? (
        <LoadingState rows={4} />
      ) : (
        <div className="space-y-4">
          {items.map((inv) => (
            <div
              key={inv.id}
              className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold">{inv.title}</h3>
                  <span className="text-[11px] text-slate-400">
                    Model: {inv.model_used || "deterministic-fallback"}
                  </span>
                </div>
                <StatusBadge status={inv.status} />
              </div>
              <p className="mt-1 text-xs text-slate-500">{inv.prompt_summary}</p>
              <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
                <div className="rounded-md bg-slate-50 p-3 text-xs dark:bg-slate-800/60">
                  <div className="mb-1 font-semibold text-emerald-700 dark:text-emerald-400">
                    Confirmed Facts
                  </div>
                  <ul className="list-disc space-y-1 pl-4">
                    {inv.confirmed_facts_json.map((f, i) => (
                      <li key={i}>{f}</li>
                    ))}
                  </ul>
                </div>
                <div className="rounded-md bg-slate-50 p-3 text-xs dark:bg-slate-800/60">
                  <div className="mb-1 font-semibold text-amber-700 dark:text-amber-400">
                    Possible Causes
                  </div>
                  <ul className="list-disc space-y-1 pl-4">
                    {inv.possible_causes_json.map((c, i) => (
                      <li key={i}>{c}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function MonitoringPage() {
  const { addToast } = useToast();
  const [items, setItems] = useState<IntegrationExecutionItem[]>([]);
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    apiClient
      .get<PaginatedResponse<IntegrationExecutionItem>>("/executions/")
      .then((res) => setItems(res.data.results))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleRetry = async (id: string) => {
    try {
      await apiClient.post(`/executions/${id}/retry/`);
      addToast("Execution retried.", "info");
      load();
    } catch {
      addToast("Retry failed.", "error");
    }
  };

  if (loading) return <LoadingState rows={4} />;
  if (items.length === 0) {
    return (
      <EmptyState
        icon={Activity}
        title="No integration executions yet"
        description="Execution telemetry will appear here after connectors run."
      />
    );
  }

  return (
    <div className="overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3">Execution ID</th>
              <th className="px-4 py-3">Data Source</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Duration</th>
              <th className="px-4 py-3">Processed</th>
              <th className="px-4 py-3">Retries</th>
              <th className="px-4 py-3">Error Details</th>
              <th className="px-4 py-3">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {items.map((ex) => (
              <tr key={ex.id}>
                <td className="px-4 py-3 font-mono text-[11px] text-slate-500">
                  {ex.id.slice(0, 8)}...
                </td>
                <td className="px-4 py-3 text-xs font-medium">{ex.data_source_name}</td>
                <td className="px-4 py-3">
                  <StatusBadge status={ex.status} />
                </td>
                <td className="px-4 py-3 text-xs">{ex.duration_ms} ms</td>
                <td className="px-4 py-3 text-xs">
                  {ex.records_processed} ({ex.records_failed} failed)
                </td>
                <td className="px-4 py-3 text-xs">{ex.retry_count}</td>
                <td className="px-4 py-3 text-xs text-slate-500">
                  {ex.error_message || "—"}
                </td>
                <td className="px-4 py-3">
                  {ex.status !== "SUCCESS" && (
                    <button
                      onClick={() => handleRetry(ex.id)}
                      className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-0.5 text-[11px] font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                    >
                      <RefreshCw className="h-3 w-3" />
                      Retry
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function ReportsPage() {
  const { addToast } = useToast();
  const [downloading, setDownloading] = useState<string | null>(null);

  const reports = [
    {
      key: "employees",
      title: "Employee Records Export",
      description: "Complete normalized employee dataset with source identification and compensation.",
    },
    {
      key: "validations",
      title: "Validation Results Report",
      description: "Detailed rule-by-rule violation report across all connected HRIS sources.",
    },
    {
      key: "reconciliations",
      title: "Cross-System Reconciliation Report",
      description: "Side-by-side field, status, salary, and effective-date discrepancies.",
    },
    {
      key: "executions",
      title: "Integration Executions Report",
      description: "Execution latency, status, processed/failed counts, and retry history.",
    },
  ];

  const handleDownload = async (reportKey: string) => {
    setDownloading(reportKey);
    try {
      const res = await apiClient.get(`/reports/export/${reportKey}/`, {
        responseType: "blob",
      });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement("a");
      link.href = url;
      link.setAttribute("download", `${reportKey}_report.csv`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      addToast(`Exported ${reportKey}_report.csv`, "success");
    } catch {
      addToast("Failed to export CSV report.", "error");
    } finally {
      setDownloading(null);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {reports.map((rep) => (
        <div
          key={rep.key}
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
          <div className="mt-4 flex justify-end border-t border-slate-100 pt-3 dark:border-slate-800">
            <button
              onClick={() => handleDownload(rep.key)}
              disabled={downloading === rep.key}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              <Download className="h-3.5 w-3.5" />
              {downloading === rep.key ? "Exporting..." : "Export CSV"}
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
