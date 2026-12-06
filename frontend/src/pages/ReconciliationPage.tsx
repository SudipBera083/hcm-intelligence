import React, { useState } from "react";
import { GitCompare, Play } from "lucide-react";
import { listDataSources } from "../api/integrations";
import { listReconciliationResults, runReconciliationJob } from "../api/quality";
import { EmptyState } from "../components/EmptyState";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";
import { useAsyncMutation } from "../hooks/useAsyncMutation";
import { useAsyncQuery } from "../hooks/useAsyncQuery";

export function ReconciliationPage() {
  const { addToast } = useToast();
  const [sourceA, setSourceA] = useState("");
  const [sourceB, setSourceB] = useState("");

  const { data: resultsData, loading, refetch } = useAsyncQuery(
    (signal) => listReconciliationResults(signal),
    [],
    {
      keepPreviousData: true,
      onError: () => addToast("Failed to load reconciliation results.", "error"),
    }
  );
  const items = resultsData?.results ?? [];

  const { data: sourcesData } = useAsyncQuery(
    (signal) => listDataSources(signal),
    []
  );
  const sources = sourcesData?.results ?? [];

  const effectiveSourceA = sourceA || (sources.length >= 2 ? sources[0].id : "");
  const effectiveSourceB = sourceB || (sources.length >= 2 ? sources[1].id : "");

  const runMutation = useAsyncMutation(runReconciliationJob);
  const running = runMutation.loading;

  const handleRunReconciliation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!effectiveSourceA || !effectiveSourceB || effectiveSourceA === effectiveSourceB) {
      addToast("Select two different data sources to reconcile.", "error");
      return;
    }
    try {
      const res = await runMutation.execute({
        source_a: effectiveSourceA,
        source_b: effectiveSourceB,
      });
      if (!res) return;
      addToast(
        `Reconciliation completed: ${res.total_compared} compared, ${res.mismatch_count} mismatched records.`,
        "success"
      );
      refetch();
    } catch {
      addToast("Reconciliation job failed.", "error");
    }
  };

  return (
    <div className="space-y-4">
      <form
        onSubmit={handleRunReconciliation}
        className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
      >
        <select
          aria-label="Source A"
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
        <span className="text-xs font-medium text-slate-400">vs</span>
        <select
          aria-label="Source B"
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
                  <th scope="col" className="px-4 py-3">Employee ID</th>
                  <th scope="col" className="px-4 py-3">Mismatch Type</th>
                  <th scope="col" className="px-4 py-3">Field</th>
                  <th scope="col" className="px-4 py-3">Source A</th>
                  <th scope="col" className="px-4 py-3">Source B</th>
                  <th scope="col" className="px-4 py-3">Severity</th>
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
