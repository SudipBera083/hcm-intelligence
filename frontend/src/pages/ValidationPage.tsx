import { Play, ShieldCheck } from "lucide-react";
import {
  listValidationResults,
  runValidationScan,
  updateValidationResultStatus,
} from "../api/quality";
import { EmptyState } from "../components/EmptyState";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";
import { useAsyncMutation } from "../hooks/useAsyncMutation";
import { useAsyncQuery } from "../hooks/useAsyncQuery";

export function ValidationPage() {
  const { addToast } = useToast();
  const {
    data,
    loading,
    refetch,
  } = useAsyncQuery((signal) => listValidationResults(signal), [], {
    keepPreviousData: true,
    onError: () => addToast("Failed to load validation results.", "error"),
  });
  const items = data?.results ?? [];

  const scanMutation = useAsyncMutation(runValidationScan);
  const statusMutation = useAsyncMutation(
    (id: string, nextStatus: "ACKNOWLEDGED" | "RESOLVED") =>
      updateValidationResultStatus(id, { status: nextStatus })
  );
  const scanning = scanMutation.loading;

  const handleRunScan = async () => {
    try {
      const res = await scanMutation.execute();
      if (!res) return;
      addToast(
        `Scanned ${res.records_scanned} records: ${res.failures_found} violations found.`,
        "info"
      );
      refetch();
    } catch {
      addToast("Validation scan failed.", "error");
    }
  };

  const handleUpdateStatus = async (
    id: string,
    nextStatus: "ACKNOWLEDGED" | "RESOLVED"
  ) => {
    try {
      await statusMutation.execute(id, nextStatus);
      addToast(`Marked as ${nextStatus}.`, "success");
      refetch();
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
                  <th scope="col" className="px-4 py-3">Employee ID</th>
                  <th scope="col" className="px-4 py-3">Rule</th>
                  <th scope="col" className="px-4 py-3">Severity</th>
                  <th scope="col" className="px-4 py-3">Description</th>
                  <th scope="col" className="px-4 py-3">Source</th>
                  <th scope="col" className="px-4 py-3">Status</th>
                  <th scope="col" className="px-4 py-3">Actions</th>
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
