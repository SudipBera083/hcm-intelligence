import { Link } from "react-router-dom";
import { ArrowRight, Bot } from "lucide-react";
import { StatusBadge } from "../StatusBadge";
import type { DashboardSummary } from "../../types/api";

interface InvestigationPreviewProps {
  investigations: DashboardSummary["recent_investigations"];
  aiEnabled: boolean;
}

export function InvestigationPreview({
  investigations = [],
  aiEnabled,
}: InvestigationPreviewProps) {
  return (
    <section
      aria-label="Evidence-based AI investigations"
      className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Evidence-Based AI Investigation Preview
            </h2>
            <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
              {aiEnabled ? "LLM Configured" : "Deterministic Fallback (No Live LLM)"}
            </span>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Persisted root-cause analyses derived from observed HRIS validation and reconciliation evidence
          </p>
        </div>
        <Link
          to="/investigations"
          className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:text-indigo-400"
        >
          View All Investigations
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      {investigations.length === 0 ? (
        <div className="flex items-center gap-2 rounded-lg border border-dashed border-slate-200 p-4 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
          <Bot className="h-4 w-4 shrink-0" aria-hidden="true" />
          No AI investigations have been generated yet.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
          {investigations.slice(0, 3).map((inv) => {
            const isDeterministic =
              inv.model_used === "deterministic-evidence-analyzer" ||
              inv.status === "AI_DISABLED";
            return (
              <div
                key={inv.id}
                className="flex flex-col justify-between rounded-lg border border-slate-100 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-950"
              >
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <span className="font-mono text-[11px] font-semibold text-indigo-600 dark:text-indigo-400">
                      {inv.target_id || "ORG_WIDE"}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <StatusBadge status={inv.severity} />
                      <StatusBadge status={inv.status} />
                    </div>
                  </div>
                  <h3 className="mt-2 text-xs font-semibold text-slate-900 dark:text-slate-100">
                    {inv.title}
                  </h3>
                  <div className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                    {inv.issue_type.replace(/_/g, " ")} •{" "}
                    {isDeterministic ? "Deterministic Evidence Analyzer" : inv.model_used}
                  </div>
                  <p className="mt-2 line-clamp-3 text-xs text-slate-600 dark:text-slate-300">
                    {inv.investigation_summary}
                  </p>
                </div>

                {inv.recommended_actions?.[0] && (
                  <div className="mt-3 border-t border-slate-200/70 pt-2.5 text-[11px] text-slate-600 dark:border-slate-800 dark:text-slate-400">
                    <strong className="text-slate-700 dark:text-slate-300">Next step:</strong>{" "}
                    {inv.recommended_actions[0]}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
