import { Activity, RefreshCw } from "lucide-react";
import {
  getMonitoringSummary,
  listBackgroundTasks,
  listIntegrationExecutions,
  retryIntegrationExecution,
} from "../api/integrations";
import { EmptyState } from "../components/EmptyState";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";
import { useAsyncMutation } from "../hooks/useAsyncMutation";
import { useAsyncQuery } from "../hooks/useAsyncQuery";

export function MonitoringPage() {
  const { addToast } = useToast();

  const { data, loading, refetch } = useAsyncQuery(
    async (signal) => {
      const [executions, summary, tasks] = await Promise.all([
        listIntegrationExecutions(signal),
        getMonitoringSummary(signal),
        listBackgroundTasks(signal),
      ]);
      return {
        items: executions.results,
        summary,
        tasks: tasks.results,
      };
    },
    [],
    {
      keepPreviousData: true,
      onError: () => addToast("Failed to load monitoring data.", "error"),
    }
  );
  const items = data?.items ?? [];
  const summary = data?.summary ?? null;
  const tasks = data?.tasks ?? [];

  const retryMutation = useAsyncMutation(retryIntegrationExecution);

  const handleRetry = async (id: string) => {
    try {
      await retryMutation.execute(id);
      addToast("Execution retried.", "info");
      refetch();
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
                  <th scope="col" className="px-4 py-3">Execution ID</th>
                  <th scope="col" className="px-4 py-3">Data Source</th>
                  <th scope="col" className="px-4 py-3">Status</th>
                  <th scope="col" className="px-4 py-3">Duration</th>
                  <th scope="col" className="px-4 py-3">Extracted</th>
                  <th scope="col" className="px-4 py-3">Created / Updated / Unchanged</th>
                  <th scope="col" className="px-4 py-3">Failed</th>
                  <th scope="col" className="px-4 py-3">Error Details</th>
                  <th scope="col" className="px-4 py-3">Action</th>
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
                  <th scope="col" className="px-4 py-2.5">Task</th>
                  <th scope="col" className="px-4 py-2.5">Status</th>
                  <th scope="col" className="px-4 py-2.5">Retries</th>
                  <th scope="col" className="px-4 py-2.5">Duration</th>
                  <th scope="col" className="px-4 py-2.5">Error</th>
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
