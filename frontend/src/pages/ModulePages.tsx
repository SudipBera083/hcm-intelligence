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
  BackgroundTaskItem,
  DataSource,
  IntegrationExecutionItem,
  MonitoringSummary,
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
  const [issueType, setIssueType] = useState("GENERAL");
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
        issue_type: issueType,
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
      setIssueType("GENERAL");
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
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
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
          <select
            value={issueType}
            onChange={(e) => setIssueType(e.target.value)}
            className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="GENERAL">Auto-Detect Issue Type</option>
            <option value="SALARY_MISMATCH">Salary Mismatch</option>
            <option value="EMPLOYMENT_STATUS_MISMATCH">Employment Status Mismatch</option>
            <option value="MISSING_EMPLOYEE">Missing Employee</option>
            <option value="DUPLICATE_EMPLOYEE">Duplicate Employee</option>
            <option value="INVALID_EMPLOYEE_INFO">Invalid Employee Info</option>
            <option value="EFFECTIVE_DATE_MISMATCH">Effective-Date Mismatch</option>
            <option value="ASSIGNMENT_MISMATCH">Assignment Mismatch</option>
            <option value="INTEGRATION_FAILURE">Integration Failure</option>
          </select>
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
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold">{inv.title}</h3>
                  <span className="text-[11px] text-slate-400">
                    {inv.issue_type.replace(/_/g, " ")} • Model:{" "}
                    {inv.model_used || "deterministic-evidence-analyzer"}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={inv.severity || "MEDIUM"} />
                  <span className="rounded border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:border-slate-700 dark:text-slate-300">
                    Confidence: {inv.confidence || "MEDIUM"}
                  </span>
                  <StatusBadge status={inv.status} />
                </div>
              </div>
              <p className="mt-2 text-xs text-slate-600 dark:text-slate-300">
                {inv.investigation_summary || inv.prompt_summary}
              </p>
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
                <div className="rounded-md bg-slate-50 p-3 text-xs dark:bg-slate-800/60">
                  <div className="mb-1 font-semibold text-indigo-700 dark:text-indigo-400">
                    Recommended Actions (Read-Only)
                  </div>
                  <ul className="list-disc space-y-1 pl-4">
                    {(inv.recommended_actions_json || []).map((a, i) => (
                      <li key={i}>{a}</li>
                    ))}
                  </ul>
                </div>
                <div className="rounded-md bg-slate-50 p-3 text-xs dark:bg-slate-800/60">
                  <div className="mb-1 font-semibold text-slate-700 dark:text-slate-300">
                    Evidence References
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {(inv.evidence_references_json || []).length === 0 ? (
                      <span className="text-slate-400">None</span>
                    ) : (
                      inv.evidence_references_json.map((ref, i) => (
                        <span
                          key={i}
                          className="rounded bg-slate-200 px-1.5 py-0.5 font-mono text-[11px] dark:bg-slate-700"
                        >
                          {ref}
                        </span>
                      ))
                    )}
                  </div>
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
  const [tasks, setTasks] = useState<BackgroundTaskItem[]>([]);
  const [summary, setSummary] = useState<MonitoringSummary | null>(null);
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    Promise.all([
      apiClient.get<PaginatedResponse<IntegrationExecutionItem>>("/executions/"),
      apiClient.get<MonitoringSummary>("/monitoring/summary/"),
      apiClient.get<PaginatedResponse<BackgroundTaskItem>>("/tasks/"),
    ])
      .then(([exRes, sumRes, taskRes]) => {
        setItems(exRes.data.results);
        setSummary(sumRes.data);
        setTasks(taskRes.data.results);
      })
      .catch(() => addToast("Failed to load monitoring data.", "error"))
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

  return (
    <div className="space-y-5">
      {summary && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
            {[
              { label: "Running", value: summary.running_tasks },
              { label: "Pending", value: summary.pending_jobs },
              { label: "Completed", value: summary.completed_tasks },
              { label: "Failed", value: summary.failed_tasks },
              { label: "Retries", value: summary.total_retries },
              { label: "Avg Duration", value: `${summary.avg_duration_ms} ms` },
              { label: "Critical Alerts", value: summary.critical_alerts },
            ].map((stat) => (
              <div
                key={stat.label}
                className="rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="text-[11px] font-medium text-slate-500">{stat.label}</div>
                <div className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100">
                  {stat.value}
                </div>
              </div>
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3 text-xs dark:border-slate-800 dark:bg-slate-900">
            <span className="font-medium text-slate-600 dark:text-slate-300">
              Last Successful Sync:{" "}
              <strong className="text-slate-900 dark:text-slate-100">
                {summary.last_successful_sync
                  ? `${summary.last_successful_sync.data_source} (${new Date(summary.last_successful_sync.completed_at).toLocaleString()})`
                  : "None recorded"}
              </strong>
            </span>
            <span className="text-slate-500">
              Broker:{" "}
              {summary.redis_status.available
                ? "Redis Connected"
                : summary.redis_status.eager_mode
                ? "Local Eager Mode (Redis optional)"
                : "Redis Unavailable"}
            </span>
          </div>
        </>
      )}

      {items.length === 0 ? (
        <EmptyState
          icon={Activity}
          title="No integration executions yet"
          description="Execution telemetry will appear here after connectors run."
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-3">Execution ID</th>
                  <th className="px-4 py-3">Data Source</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Duration</th>
                  <th className="px-4 py-3">Extracted</th>
                  <th className="px-4 py-3">Created / Updated / Unchanged</th>
                  <th className="px-4 py-3">Failed</th>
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
                    <td className="px-4 py-3 text-xs">{ex.records_extracted}</td>
                    <td className="px-4 py-3 text-xs">
                      {ex.records_created} / {ex.records_updated} / {ex.records_unchanged}
                    </td>
                    <td className="px-4 py-3 text-xs">{ex.records_failed}</td>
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
      )}

      {tasks.length > 0 && (
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <div className="border-b border-slate-200 px-4 py-3 text-xs font-semibold text-slate-700 dark:border-slate-800 dark:text-slate-200">
            Background Task Queue History ({tasks.length})
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Task</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Retries</th>
                  <th className="px-4 py-2.5">Duration</th>
                  <th className="px-4 py-2.5">Error</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {tasks.slice(0, 10).map((t) => (
                  <tr key={t.id}>
                    <td className="px-4 py-2.5 font-mono">{t.task_name}</td>
                    <td className="px-4 py-2.5">
                      <StatusBadge status={t.status} />
                    </td>
                    <td className="px-4 py-2.5">
                      {t.retry_count}/{t.max_retries}
                    </td>
                    <td className="px-4 py-2.5">{t.duration_ms} ms</td>
                    <td className="px-4 py-2.5 text-slate-500">{t.error_message || "—"}</td>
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

export function ReportsPage() {
  const { addToast } = useToast();
  const [downloading, setDownloading] = useState<string | null>(null);

  const reports = [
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

  const handleDownload = async (endpoint: string, filename: string, key: string) => {
    setDownloading(key);
    try {
      const res = await apiClient.get(endpoint, { responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement("a");
      link.href = url;
      link.setAttribute("download", filename);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      addToast(`Exported ${filename}`, "success");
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
                onClick={() =>
                  handleDownload(
                    `/reports/export/${rep.csvKey}/`,
                    `${rep.csvKey}_report.csv`,
                    `csv-${rep.csvKey}`
                  )
                }
                disabled={downloading === `csv-${rep.csvKey}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                <Download className="h-3.5 w-3.5" />
                {downloading === `csv-${rep.csvKey}` ? "Exporting..." : "Export CSV"}
              </button>
            )}
            <button
              onClick={() =>
                handleDownload(
                  `/reports/pdf/${rep.pdfKey}/`,
                  `${rep.pdfKey}_report.pdf`,
                  `pdf-${rep.pdfKey}`
                )
              }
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
