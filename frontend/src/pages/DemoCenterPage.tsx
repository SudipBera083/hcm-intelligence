import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  Compass,
  Database,
  Download,
  ExternalLink,
  FileText,
  GitCompare,
  Play,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import {
  retryIntegrationExecution,
  syncDataSourceAsync,
  testDataSourceConnection,
} from "../api/integrations";
import {
  createInvestigation,
  getDemoWorkflow,
  listReconciliationResults,
  runReconciliationJob,
  runValidationScan,
} from "../api/quality";
import { exportPdfReport } from "../api/reports";
import { EmptyState } from "../components/EmptyState";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";
import { useAsyncQuery } from "../hooks/useAsyncQuery";
import type {
  DemoStageStatus,
  ReconciliationResultsParams,
} from "../types/api";

interface PendingConfirmation {
  title: string;
  description: string;
  confirmLabel: string;
  onConfirm: () => Promise<void>;
}

const STAGE_STYLES: Record<
  DemoStageStatus,
  { label: string; className: string; icon: typeof CheckCircle2 }
> = {
  COMPLETED: {
    label: "COMPLETED",
    className:
      "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300",
    icon: CheckCircle2,
  },
  RUNNING: {
    label: "RUNNING",
    className:
      "border-indigo-200 bg-indigo-50 text-indigo-700 dark:border-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300",
    icon: RefreshCw,
  },
  NEEDS_ATTENTION: {
    label: "NEEDS ATTENTION",
    className:
      "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-300",
    icon: AlertTriangle,
  },
  FAILED: {
    label: "FAILED",
    className:
      "border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-800 dark:bg-rose-950/60 dark:text-rose-300",
    icon: XCircle,
  },
  NOT_STARTED: {
    label: "NOT STARTED",
    className:
      "border-slate-200 bg-slate-100 text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300",
    icon: Clock,
  },
};

function StageStatusPill({ status }: { status: DemoStageStatus }) {
  const cfg = STAGE_STYLES[status] ?? STAGE_STYLES.NOT_STARTED;
  const Icon = cfg.icon;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${cfg.className}`}
    >
      <Icon className="h-3 w-3" aria-hidden="true" />
      {cfg.label}
    </span>
  );
}

function formatTs(ts: string | null | undefined): string {
  if (!ts) return "Not executed yet";
  const d = new Date(ts);
  return Number.isNaN(d.getTime()) ? ts : d.toLocaleString();
}

export function DemoCenterPage() {
  const { addToast } = useToast();
  const [confirmAction, setConfirmAction] = useState<PendingConfirmation | null>(
    null
  );
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [sourceA, setSourceA] = useState("");
  const [sourceB, setSourceB] = useState("");
  const [reportState, setReportState] = useState<{
    status: "idle" | "loading" | "success" | "error";
    message: string;
  }>({ status: "idle", message: "" });

  // Paginated & filtered reconciliation findings state
  const [reconFilter, setReconFilter] = useState<ReconciliationResultsParams>({
    page: 1,
    mismatch_type: "",
    severity: "",
    resolution_status: "",
    search: "",
  });

  const {
    data: workflow,
    loading,
    error,
    refetch,
  } = useAsyncQuery((signal) => getDemoWorkflow(signal), [], {
    keepPreviousData: true,
    onError: () => addToast("Failed to load guided demo workflow.", "error"),
  });

  const cleanReconParams = useCallback((): ReconciliationResultsParams => {
    const out: ReconciliationResultsParams = { page: reconFilter.page ?? 1 };
    if (reconFilter.mismatch_type) out.mismatch_type = reconFilter.mismatch_type;
    if (reconFilter.severity) out.severity = reconFilter.severity;
    if (reconFilter.resolution_status)
      out.resolution_status = reconFilter.resolution_status;
    if (reconFilter.search?.trim()) out.search = reconFilter.search.trim();
    return out;
  }, [reconFilter]);

  const {
    data: reconResults,
    loading: reconLoading,
    refetch: refetchReconResults,
  } = useAsyncQuery(
    (signal) => listReconciliationResults(cleanReconParams(), signal),
    [
      reconFilter.page,
      reconFilter.mismatch_type,
      reconFilter.severity,
      reconFilter.resolution_status,
      reconFilter.search,
    ],
    { keepPreviousData: true }
  );

  // Controlled polling every 3s ONLY while an async stage is RUNNING
  const isAsyncRunning =
    workflow?.stages.synchronization.status === "RUNNING" ||
    workflow?.stages.reconciliation.status === "RUNNING";

  useEffect(() => {
    if (!isAsyncRunning) return;
    const timer = window.setInterval(() => {
      refetch();
    }, 3000);
    return () => window.clearInterval(timer);
  }, [isAsyncRunning, refetch]);

  const sources = workflow?.sources ?? [];
  const effectiveSourceA =
    sourceA ||
    workflow?.latest_reconciliation?.source_a_id ||
    (sources.length >= 2 ? sources[0].id : "");
  const effectiveSourceB =
    sourceB ||
    workflow?.latest_reconciliation?.source_b_id ||
    (sources.length >= 2 ? sources[1].id : "");

  const runWithBusy = async (key: string, fn: () => Promise<void>) => {
    setBusyKey(key);
    try {
      await fn();
    } finally {
      setBusyKey(null);
    }
  };

  const handleTestConnection = async (sourceId: string, name: string) => {
    await runWithBusy(`test:${sourceId}`, async () => {
      try {
        const res = await testDataSourceConnection(sourceId);
        addToast(
          res.success
            ? `${name}: ${res.message}`
            : `${name} failed: ${res.message}`,
          res.success ? "success" : "error"
        );
        refetch();
      } catch {
        addToast(`Connection test failed for ${name}.`, "error");
      }
    });
  };

  const handleRequestSync = (sourceId: string, name: string) => {
    setConfirmAction({
      title: `Synchronize ${name}`,
      description:
        "Dispatch an idempotent asynchronous synchronization task using the synthetic/mock connector. Existing unchanged records are preserved without destructive duplication.",
      confirmLabel: "Start Synchronization",
      onConfirm: async () => {
        await runWithBusy(`sync:${sourceId}`, async () => {
          try {
            const res = await syncDataSourceAsync(sourceId);
            addToast(
              res.duplicate_prevented
                ? `Sync already active for ${name} (task ${res.task.status}).`
                : `Sync dispatched for ${name} (${res.task.status}).`,
              res.duplicate_prevented ? "info" : "success"
            );
            refetch();
          } catch (err: unknown) {
            const statusCode = (err as { response?: { status?: number } })?.response
              ?.status;
            if (statusCode === 409) {
              addToast(`Sync task already running for ${name}.`, "info");
              refetch();
            } else {
              addToast(`Failed to dispatch sync for ${name}.`, "error");
            }
          }
        });
      },
    });
  };

  const handleRetryExecution = async (executionId: string, sourceName: string) => {
    await runWithBusy(`retry:${executionId}`, async () => {
      try {
        await retryIntegrationExecution(executionId);
        addToast(`Retried execution for ${sourceName}.`, "success");
        refetch();
      } catch {
        addToast(`Retry failed for ${sourceName}.`, "error");
      }
    });
  };

  const handleRequestValidation = () => {
    setConfirmAction({
      title: "Run Enterprise Data Validation Scan",
      description:
        "Evaluate all active validation rules (VAL-001 through VAL-018) across monitored employee and assignment records and refresh open findings.",
      confirmLabel: "Run Validation Scan",
      onConfirm: async () => {
        await runWithBusy("validation", async () => {
          try {
            const res = await runValidationScan();
            addToast(
              `Evaluated ${res.records_scanned.toLocaleString()} records: ${res.failures_found.toLocaleString()} violations found.`,
              "info"
            );
            refetch();
          } catch {
            addToast("Validation scan failed.", "error");
          }
        });
      },
    });
  };

  const handleRequestReconciliation = () => {
    if (!effectiveSourceA || !effectiveSourceB || effectiveSourceA === effectiveSourceB) {
      addToast("Select two distinct data sources to reconcile.", "error");
      return;
    }
    setConfirmAction({
      title: "Execute Cross-System Reconciliation",
      description:
        "Compare employee and assignment records between the two selected HR sources to detect salary, status, department, effective date, and missing-record discrepancies.",
      confirmLabel: "Run Reconciliation",
      onConfirm: async () => {
        await runWithBusy("reconciliation", async () => {
          try {
            const res = await runReconciliationJob({
              source_a: effectiveSourceA,
              source_b: effectiveSourceB,
            });
            addToast(
              `Reconciliation completed: ${res.total_compared.toLocaleString()} compared, ${res.mismatch_count.toLocaleString()} mismatched.`,
              "success"
            );
            refetch();
            refetchReconResults();
          } catch {
            addToast("Reconciliation execution failed.", "error");
          }
        });
      },
    });
  };

  const handleLaunchInvestigation = async (target: {
    title: string;
    target_type: string;
    target_id: string;
    issue_type: string;
  }) => {
    await runWithBusy(`investigate:${target.target_id}`, async () => {
      try {
        const created = await createInvestigation({
          title: target.title,
          target_type: target.target_type,
          target_id: target.target_id,
          issue_type: target.issue_type,
          prompt_summary:
            "Investigate persisted validation and cross-system reconciliation evidence.",
        });
        addToast(
          `Investigation created (${created.model_used === "deterministic-fallback" ? "Deterministic Fallback" : created.model_used}).`,
          "success"
        );
        refetch();
      } catch {
        addToast("Failed to launch AI investigation.", "error");
      }
    });
  };

  const handleDownloadExecutivePdf = async () => {
    setReportState({
      status: "loading",
      message: "Generating executive PDF report from persisted metrics...",
    });
    await runWithBusy("report-pdf", async () => {
      try {
        const blob = await exportPdfReport("executive-quality");
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = "executive-quality_report.pdf";
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.URL.revokeObjectURL(url);
        setReportState({
          status: "success",
          message: "Executive PDF report generated and downloaded.",
        });
        addToast("Executive PDF report downloaded.", "success");
        refetch();
      } catch {
        setReportState({
          status: "error",
          message: "Failed to generate executive PDF report.",
        });
        addToast("Executive PDF export failed.", "error");
      }
    });
  };

  if (loading && !workflow) {
    return <LoadingState rows={6} />;
  }

  if (error && !workflow) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
        <p className="font-medium">Unable to load Guided Demo Center.</p>
        <p className="mt-1 text-xs opacity-90">
          Verify your session and backend API availability, then retry.
        </p>
        <button
          type="button"
          onClick={() => refetch()}
          className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-700"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      </div>
    );
  }

  if (!workflow) return null;

  const { organization, safety, summary, stages, latest_reconciliation } = workflow;
  const reconItems = reconResults?.results ?? [];
  const reconCount = reconResults?.count ?? 0;

  return (
    <div className="space-y-6">
      {/* Confirmation Dialog */}
      {confirmAction && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="demo-confirm-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-5 shadow-xl dark:border-slate-800 dark:bg-slate-900">
            <h3
              id="demo-confirm-title"
              className="text-base font-semibold text-slate-900 dark:text-slate-100"
            >
              {confirmAction.title}
            </h3>
            <p className="mt-2 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
              {confirmAction.description}
            </p>
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmAction(null)}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={async () => {
                  const action = confirmAction;
                  setConfirmAction(null);
                  await action.onConfirm();
                }}
                className="rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
              >
                {confirmAction.confirmLabel}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Executive Organization & Safety Banner */}
      <section
        aria-label="Enterprise Demo Context"
        className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <Compass className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                {organization.name}
              </h2>
              {organization.is_synthetic_demo && (
                <span className="rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold tracking-wide text-indigo-700 dark:border-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300">
                  SYNTHETIC ENTERPRISE DEMO
                </span>
              )}
              <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-[11px] font-medium text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
                {safety.live_oracle_allowed ? "Live Oracle Enabled" : "Synthetic / Mock Mode"}
              </span>
              <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-[11px] font-medium text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
                {safety.ai_enabled ? "LLM Configured" : "Deterministic AI Fallback"}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              End-to-end guided workflow backed by persisted HR records, validation rules,
              reconciliation jobs, and evidence-backed investigations.
            </p>
          </div>
          <button
            type="button"
            onClick={() => refetch()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isAsyncRunning ? "animate-spin" : ""}`} />
            Refresh State
          </button>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-3 border-t border-slate-100 pt-4 sm:grid-cols-5 dark:border-slate-800">
          <div>
            <div className="text-[11px] text-slate-500">Employee Records</div>
            <div className="text-lg font-semibold text-slate-900 dark:text-slate-100">
              {summary.total_employees.toLocaleString()}
            </div>
          </div>
          <div>
            <div className="text-[11px] text-slate-500">Connected Sources</div>
            <div className="text-lg font-semibold text-slate-900 dark:text-slate-100">
              {summary.connected_sources}
            </div>
          </div>
          <div>
            <div className="text-[11px] text-slate-500">Data Quality Score</div>
            <div className="text-lg font-semibold text-slate-900 dark:text-slate-100">
              {summary.overall_quality_score}%
            </div>
          </div>
          <div>
            <div className="text-[11px] text-slate-500">Open Validations</div>
            <div className="text-lg font-semibold text-slate-900 dark:text-slate-100">
              {summary.open_failures.toLocaleString()}
            </div>
          </div>
          <div>
            <div className="text-[11px] text-slate-500">Pending Investigations</div>
            <div className="text-lg font-semibold text-slate-900 dark:text-slate-100">
              {summary.pending_investigations}
            </div>
          </div>
        </div>
      </section>

      {/* 6-Stage Progress Overview */}
      <section aria-label="Workflow Progress Overview" className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {[
          {
            key: "1. Data Sources",
            status: stages.data_sources.status,
            metric: `${stages.data_sources.count ?? 0} sources`,
            ts: stages.data_sources.last_executed_at,
          },
          {
            key: "2. Synchronization",
            status: stages.synchronization.status,
            metric: `${stages.synchronization.active_task_count ?? 0} active tasks`,
            ts: stages.synchronization.last_executed_at,
          },
          {
            key: "3. Validation",
            status: stages.validation.status,
            metric: `${(stages.validation.open_failures ?? 0).toLocaleString()} open failures`,
            ts: stages.validation.last_executed_at,
          },
          {
            key: "4. Reconciliation",
            status: stages.reconciliation.status,
            metric: `${(stages.reconciliation.mismatch_count ?? 0).toLocaleString()} mismatched employees`,
            ts: stages.reconciliation.last_executed_at,
          },
          {
            key: "5. Investigation",
            status: stages.investigation.status,
            metric: `${stages.investigation.total_count ?? 0} investigations`,
            ts: stages.investigation.last_executed_at,
          },
          {
            key: "6. Reporting",
            status: stages.reporting.status,
            metric: stages.reporting.last_report_type || "No report exported",
            ts: stages.reporting.last_executed_at,
          },
        ].map((item) => (
          <div
            key={item.key}
            className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-800 dark:text-slate-200">
                {item.key}
              </span>
              <StageStatusPill status={item.status} />
            </div>
            <div className="mt-2 text-sm font-medium text-slate-900 dark:text-slate-100">
              {item.metric}
            </div>
            <div className="mt-1 text-[11px] text-slate-500">
              Last run: {formatTs(item.ts)}
            </div>
          </div>
        ))}
      </section>

      {/* Stage 1 & 2: Data Sources & Synchronization */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Stages 1 &amp; 2 — Connected HR Sources &amp; Synchronization
            </h3>
            <StageStatusPill status={stages.synchronization.status} />
          </div>
          <Link
            to="/data-sources"
            className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
          >
            Inspect Data Sources <ExternalLink className="h-3 w-3" />
          </Link>
        </div>

        {sources.length === 0 ? (
          <div className="mt-4">
            <EmptyState
              icon={Database}
              title="No HR data sources configured"
              description="Register synthetic or mock HRIS sources to begin ingestion."
            />
          </div>
        ) : (
          <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
            {sources.map((src) => (
              <div
                key={src.id}
                className="rounded-lg border border-slate-200 p-4 dark:border-slate-800"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                        {src.name}
                      </span>
                      {src.is_synthetic && (
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                          Synthetic / Mock
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-500">
                      {src.source_type} • {src.employee_count.toLocaleString()} records
                    </div>
                  </div>
                  <StatusBadge status={src.connection_status} />
                </div>

                {src.latest_execution ? (
                  <div className="mt-3 rounded bg-slate-50 p-2.5 text-xs text-slate-600 dark:bg-slate-950 dark:text-slate-300">
                    <div className="flex items-center justify-between">
                      <span>Last Sync: {src.latest_execution.status}</span>
                      <span>
                        {src.latest_execution.records_processed.toLocaleString()} processed (
                        {src.latest_execution.duration_ms} ms)
                      </span>
                    </div>
                    {src.latest_execution.error_message && (
                      <p className="mt-1 text-rose-600 dark:text-rose-400">
                        {src.latest_execution.error_message}
                      </p>
                    )}
                  </div>
                ) : (
                  <div className="mt-3 text-xs text-slate-500">
                    No synchronization execution recorded yet.
                  </div>
                )}

                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={busyKey === `test:${src.id}`}
                    onClick={() => handleTestConnection(src.id, src.name)}
                    className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-60 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                  >
                    {busyKey === `test:${src.id}` ? "Testing..." : "Test Connection"}
                  </button>
                  <button
                    type="button"
                    disabled={busyKey === `sync:${src.id}`}
                    onClick={() => handleRequestSync(src.id, src.name)}
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
                  >
                    <Play className="h-3 w-3" />
                    {busyKey === `sync:${src.id}` ? "Syncing..." : "Sync Now"}
                  </button>
                  {src.latest_execution?.status === "FAILED" && (
                    <button
                      type="button"
                      disabled={busyKey === `retry:${src.latest_execution.id}`}
                      onClick={() =>
                        handleRetryExecution(src.latest_execution!.id, src.name)
                      }
                      className="inline-flex items-center gap-1 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-700 disabled:opacity-60"
                    >
                      <RefreshCw className="h-3 w-3" />
                      Retry Failed Sync
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Stage 3: Data Validation */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Stage 3 — Data Quality Validation (VAL-001 to VAL-018)
            </h3>
            <StageStatusPill status={stages.validation.status} />
          </div>
          <div className="flex items-center gap-3">
            <Link
              to="/validation"
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
            >
              View All Failures <ExternalLink className="h-3 w-3" />
            </Link>
            <button
              type="button"
              disabled={busyKey === "validation"}
              onClick={handleRequestValidation}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              <Play className="h-3.5 w-3.5" />
              {busyKey === "validation" ? "Scanning..." : "Run Validation Scan"}
            </button>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-800">
            <div className="text-xs font-medium text-slate-500">
              Records Evaluated: {workflow.validation_breakdown.total_evaluated.toLocaleString()} •
              Open Failures: {workflow.validation_breakdown.open_failures.toLocaleString()}
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              {workflow.validation_breakdown.by_severity.length === 0 ? (
                <span className="text-xs text-slate-500">No open validation failures.</span>
              ) : (
                workflow.validation_breakdown.by_severity.map((s) => (
                  <div
                    key={s.severity}
                    className="flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1 text-xs dark:border-slate-700"
                  >
                    <StatusBadge status={s.severity} />
                    <span className="font-semibold">{s.count.toLocaleString()}</span>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-800">
            <div className="text-xs font-medium text-slate-500">Top Triggered Rules</div>
            <div className="mt-2 space-y-1.5">
              {workflow.validation_breakdown.top_rules.length === 0 ? (
                <span className="text-xs text-slate-500">No active rule violations.</span>
              ) : (
                workflow.validation_breakdown.top_rules.slice(0, 4).map((r) => (
                  <div
                    key={r.rule_code}
                    className="flex items-center justify-between text-xs"
                  >
                    <span className="truncate text-slate-700 dark:text-slate-300">
                      <strong className="font-mono">{r.rule_code}</strong> • {r.name}
                    </span>
                    <span className="font-semibold text-slate-900 dark:text-slate-100">
                      {r.open_count.toLocaleString()}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </section>

      {/* Stage 4: Cross-System Reconciliation */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <GitCompare className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Stage 4 — Cross-System Reconciliation
            </h3>
            <StageStatusPill status={stages.reconciliation.status} />
          </div>
          <Link
            to="/reconciliation"
            className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
          >
            Open Reconciliation Console <ExternalLink className="h-3 w-3" />
          </Link>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <select
            aria-label="Demo Source A"
            value={effectiveSourceA}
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
          <span className="text-xs text-slate-400">vs</span>
          <select
            aria-label="Demo Source B"
            value={effectiveSourceB}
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
            type="button"
            disabled={busyKey === "reconciliation"}
            onClick={handleRequestReconciliation}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <Play className="h-3.5 w-3.5" />
            {busyKey === "reconciliation" ? "Reconciling..." : "Execute Reconciliation"}
          </button>
        </div>

        {latest_reconciliation && (
          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-6">
            {[
              ["Compared", latest_reconciliation.total_employees_compared],
              ["Matched", latest_reconciliation.matched_count],
              ["Mismatched", latest_reconciliation.mismatch_count],
              ["Missing in A", latest_reconciliation.missing_in_source_a],
              ["Missing in B", latest_reconciliation.missing_in_source_b],
              ["Duplicates", latest_reconciliation.duplicate_count],
            ].map(([label, val]) => (
              <div
                key={String(label)}
                className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-center dark:border-slate-800 dark:bg-slate-950"
              >
                <div className="text-[11px] text-slate-500">{label}</div>
                <div className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  {Number(val).toLocaleString()}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Paginated Discrepancy Findings with Filters */}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <input
            type="search"
            aria-label="Filter by employee identifier"
            placeholder="Employee ID..."
            value={reconFilter.search ?? ""}
            onChange={(e) =>
              setReconFilter((prev) => ({ ...prev, search: e.target.value, page: 1 }))
            }
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
          />
          <select
            aria-label="Filter by discrepancy category"
            value={reconFilter.mismatch_type ?? ""}
            onChange={(e) =>
              setReconFilter((prev) => ({
                ...prev,
                mismatch_type: e.target.value,
                page: 1,
              }))
            }
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="">All Categories</option>
            <option value="SALARY_MISMATCH">Salary Mismatch</option>
            <option value="STATUS_MISMATCH">Status Mismatch</option>
            <option value="FIELD_MISMATCH">Field Mismatch</option>
            <option value="MISSING_IN_SOURCE_A">Missing in Source A</option>
            <option value="MISSING_IN_SOURCE_B">Missing in Source B</option>
            <option value="DUPLICATE_RECORD">Duplicate Record</option>
          </select>
          <select
            aria-label="Filter by severity"
            value={reconFilter.severity ?? ""}
            onChange={(e) =>
              setReconFilter((prev) => ({ ...prev, severity: e.target.value, page: 1 }))
            }
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </select>
          <select
            aria-label="Filter by resolution status"
            value={reconFilter.resolution_status ?? ""}
            onChange={(e) =>
              setReconFilter((prev) => ({
                ...prev,
                resolution_status: e.target.value,
                page: 1,
              }))
            }
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="">All Statuses</option>
            <option value="OPEN">OPEN</option>
            <option value="RESOLVED">RESOLVED</option>
          </select>
        </div>

        <div className="mt-3 overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
          {reconLoading && reconItems.length === 0 ? (
            <div className="p-4 text-xs text-slate-500">Loading findings...</div>
          ) : reconItems.length === 0 ? (
            <div className="p-4 text-xs text-slate-500">
              No field-level discrepancy records match the selected filters.
            </div>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                <tr>
                  <th className="px-3 py-2">Employee</th>
                  <th className="px-3 py-2">Category</th>
                  <th className="px-3 py-2">Field</th>
                  <th className="px-3 py-2">Source A</th>
                  <th className="px-3 py-2">Source B</th>
                  <th className="px-3 py-2">Severity</th>
                  <th className="px-3 py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {reconItems.slice(0, 5).map((item) => (
                  <tr key={item.id}>
                    <td className="px-3 py-2 font-mono font-medium">
                      <Link
                        to={`/employees?search=${encodeURIComponent(item.employee_identifier)}`}
                        className="text-indigo-600 hover:underline dark:text-indigo-400"
                      >
                        {item.employee_identifier}
                      </Link>
                    </td>
                    <td className="px-3 py-2">{item.mismatch_type}</td>
                    <td className="px-3 py-2">{item.field_name}</td>
                    <td className="px-3 py-2">{item.source_a_value || "-"}</td>
                    <td className="px-3 py-2">{item.source_b_value || "-"}</td>
                    <td className="px-3 py-2">
                      <StatusBadge status={item.severity} />
                    </td>
                    <td className="px-3 py-2">
                      <StatusBadge status={item.resolution_status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        {reconCount > 0 && (
          <div className="mt-2 flex items-center justify-between text-xs text-slate-500">
            <span>
              Total field-level findings: {reconCount.toLocaleString()} (Page{" "}
              {reconFilter.page ?? 1})
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={(reconFilter.page ?? 1) <= 1}
                onClick={() =>
                  setReconFilter((prev) => ({
                    ...prev,
                    page: Math.max(1, (prev.page ?? 1) - 1),
                  }))
                }
                className="rounded border border-slate-200 px-2 py-0.5 disabled:opacity-50 dark:border-slate-700"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={!reconResults?.next}
                onClick={() =>
                  setReconFilter((prev) => ({
                    ...prev,
                    page: (prev.page ?? 1) + 1,
                  }))
                }
                className="rounded border border-slate-200 px-2 py-0.5 disabled:opacity-50 dark:border-slate-700"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </section>

      {/* Stage 5: AI Investigation */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Bot className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Stage 5 — Evidence-Backed AI Investigations
            </h3>
            <StageStatusPill status={stages.investigation.status} />
          </div>
          <Link
            to="/investigations"
            className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
          >
            Open Investigation Workspace <ExternalLink className="h-3 w-3" />
          </Link>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-2">
          {workflow.sample_targets.length === 0 ? (
            <span className="text-xs text-slate-500">
              Run validation or reconciliation to populate target findings for investigation.
            </span>
          ) : (
            workflow.sample_targets.map((t) => (
              <button
                key={t.target_id}
                type="button"
                disabled={busyKey === `investigate:${t.target_id}`}
                onClick={() => handleLaunchInvestigation(t)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                <Bot className="h-3.5 w-3.5" />
                {busyKey === `investigate:${t.target_id}`
                  ? "Analyzing..."
                  : `Investigate ${t.label}`}
              </button>
            ))
          )}
        </div>

        <div className="mt-4 space-y-2.5">
          {workflow.recent_investigations.length === 0 ? (
            <div className="text-xs text-slate-500">
              No investigations created yet. Launch one from a detected issue above.
            </div>
          ) : (
            workflow.recent_investigations.slice(0, 3).map((inv) => (
              <div
                key={inv.id}
                className="rounded-lg border border-slate-200 p-3 dark:border-slate-800"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                      {inv.title}
                    </span>
                    <StatusBadge status={inv.severity} />
                    <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-800 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                      {inv.used_fallback
                        ? "Deterministic Fallback (No Live LLM)"
                        : `Live LLM (${inv.model_used})`}
                    </span>
                  </div>
                  <span className="font-mono text-[11px] text-slate-500">
                    Target: {inv.target_id || inv.target_type}
                  </span>
                </div>
                <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-300">
                  {inv.investigation_summary}
                </p>
                {inv.recommended_actions.length > 0 && (
                  <p className="mt-1 text-[11px] text-indigo-700 dark:text-indigo-300">
                    Recommended: {inv.recommended_actions[0]}
                  </p>
                )}
              </div>
            ))
          )}
        </div>
      </section>

      {/* Stage 6: Executive Reporting */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Stage 6 — Executive Data Quality Report
            </h3>
            <StageStatusPill status={stages.reporting.status} />
          </div>
          <Link
            to="/reports"
            className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
          >
            All CSV &amp; PDF Reports <ExternalLink className="h-3 w-3" />
          </Link>
        </div>

        <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
          Generate a database-backed Executive Data Quality PDF containing organization
          overview, four quality dimensions, validation breakdown, reconciliation summary,
          critical findings, AI investigation summaries, and synthetic data disclaimer.
        </p>

        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={busyKey === "report-pdf"}
            onClick={handleDownloadExecutivePdf}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <Download className="h-3.5 w-3.5" />
            {busyKey === "report-pdf"
              ? "Generating PDF..."
              : "Generate & Download Executive PDF"}
          </button>
          {reportState.status !== "idle" && (
            <span
              className={`text-xs ${
                reportState.status === "error"
                  ? "text-rose-600 dark:text-rose-400"
                  : "text-emerald-600 dark:text-emerald-400"
              }`}
            >
              {reportState.message}
            </span>
          )}
        </div>
      </section>
    </div>
  );
}
