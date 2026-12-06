import { Link } from "react-router-dom";
import { ArrowRight, GitCompare } from "lucide-react";
import { StatusBadge } from "../StatusBadge";
import type { DashboardSummary } from "../../types/api";

interface ReconciliationSummaryProps {
  reconciliation: DashboardSummary["latest_reconciliation"];
}

export function ReconciliationSummary({ reconciliation }: ReconciliationSummaryProps) {
  return (
    <section
      aria-label="Reconciliation overview"
      className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Cross-System Reconciliation Overview
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Mutually exclusive employee-match counts (distinct from field-level mismatch rows)
          </p>
        </div>
        <Link
          to="/reconciliation"
          className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:text-indigo-400"
        >
          Inspect Reconciliation
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      {!reconciliation ? (
        <div className="rounded-lg border border-dashed border-slate-200 p-4 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
          No completed reconciliation job recorded yet. Run a reconciliation job to compare both HR sources.
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-100 bg-slate-50 px-4 py-3 text-xs dark:border-slate-800 dark:bg-slate-950">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-slate-900 dark:text-slate-100">
                {reconciliation.source_a_name}
              </span>
              <GitCompare className="h-3.5 w-3.5 text-indigo-500" aria-hidden="true" />
              <span className="font-semibold text-slate-900 dark:text-slate-100">
                {reconciliation.source_b_name}
              </span>
            </div>
            <StatusBadge status={reconciliation.status} />
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {[
              {
                label: "Compared",
                value: reconciliation.total_compared,
                tone: "text-slate-900 dark:text-slate-100",
              },
              {
                label: "Matched",
                value: reconciliation.matched_count,
                tone: "text-emerald-700 dark:text-emerald-400",
              },
              {
                label: "Mismatched",
                value: reconciliation.mismatch_count,
                tone: "text-amber-700 dark:text-amber-400",
              },
              {
                label: "Missing in Source A",
                value: reconciliation.missing_in_a_count,
                tone: "text-rose-700 dark:text-rose-400",
              },
              {
                label: "Missing in Source B",
                value: reconciliation.missing_in_b_count,
                tone: "text-rose-700 dark:text-rose-400",
              },
              {
                label: "Potential Duplicates",
                value: reconciliation.duplicate_count,
                tone: "text-rose-700 dark:text-rose-400",
              },
            ].map((item) => (
              <div
                key={item.label}
                className="rounded-lg border border-slate-100 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950"
              >
                <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                  {item.label}
                </div>
                <div className={`mt-1 text-lg font-semibold ${item.tone}`}>
                  {item.value.toLocaleString()}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
