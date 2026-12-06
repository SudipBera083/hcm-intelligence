import { Building2, Clock, Database, GitCompare, ShieldCheck, Users } from "lucide-react";
import type { DashboardSummary } from "../../types/api";

interface OrganizationHeaderProps {
  summary: DashboardSummary;
}

export function OrganizationHeader({ summary }: OrganizationHeaderProps) {
  const { organization, kpis, latest_reconciliation } = summary;
  const isDemo =
    organization.is_synthetic_demo ||
    organization.industry === "SYNTHETIC_ENTERPRISE_DEMO" ||
    organization.name === "Northstar Global Enterprises";

  return (
    <section
      aria-label="Organization overview"
      className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <Building2 className="h-5 w-5 text-indigo-600 dark:text-indigo-400" aria-hidden="true" />
            <h2 className="text-lg font-semibold tracking-tight text-slate-900 dark:text-slate-100">
              {organization.name}
            </h2>
            {isDemo && (
              <span className="rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold tracking-wide text-indigo-700 dark:border-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300">
                SYNTHETIC ENTERPRISE DEMO
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {organization.industry ? `${organization.industry.replace(/_/g, " ")} • ` : ""}
            {organization.plan_tier} Plan • Read-only synthetic HR intelligence environment
          </p>
        </div>

        <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2 dark:border-slate-800 dark:bg-slate-950">
          <ShieldCheck className="h-4 w-4 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
          <div className="text-right">
            <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
              Data Quality Score
            </div>
            <div className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {kpis.data_quality_score}%
            </div>
          </div>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-3 border-t border-slate-100 pt-4 text-xs sm:grid-cols-2 lg:grid-cols-4 dark:border-slate-800">
        <div className="flex items-center gap-2 text-slate-600 dark:text-slate-300">
          <Users className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
          <span>
            <strong className="text-slate-900 dark:text-slate-100">
              {kpis.total_employees.toLocaleString()}
            </strong>{" "}
            source records monitored
          </span>
        </div>
        <div className="flex items-center gap-2 text-slate-600 dark:text-slate-300">
          <Database className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
          <span>
            <strong className="text-slate-900 dark:text-slate-100">
              {kpis.connected_sources} / {kpis.total_sources}
            </strong>{" "}
            connected HRIS sources
          </span>
        </div>
        <div className="flex items-center gap-2 text-slate-600 dark:text-slate-300">
          <Clock className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
          <span>
            Last sync:{" "}
            <strong className="text-slate-900 dark:text-slate-100">
              {kpis.last_successful_sync_at
                ? new Date(kpis.last_successful_sync_at).toLocaleString()
                : "Not recorded"}
            </strong>
          </span>
        </div>
        <div className="flex items-center gap-2 text-slate-600 dark:text-slate-300">
          <GitCompare className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
          <span>
            Last reconciliation:{" "}
            <strong className="text-slate-900 dark:text-slate-100">
              {latest_reconciliation?.completed_at
                ? new Date(latest_reconciliation.completed_at).toLocaleString()
                : "Not run yet"}
            </strong>
          </span>
        </div>
      </div>
    </section>
  );
}
