import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  CheckCircle2,
  Database,
  GitCompare,
  ShieldAlert,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getDashboardSummary } from "../api/quality";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import { ExecutiveMetricCard } from "../components/dashboard/ExecutiveMetricCard";
import { InvestigationPreview } from "../components/dashboard/InvestigationPreview";
import { OrganizationHeader } from "../components/dashboard/OrganizationHeader";
import { ReconciliationSummary } from "../components/dashboard/ReconciliationSummary";
import { useAsyncQuery } from "../hooks/useAsyncQuery";

export function DashboardPage() {
  const { data, loading, error, refetch } = useAsyncQuery(
    (signal) => getDashboardSummary(signal),
    []
  );

  if (loading) return <LoadingState rows={6} />;

  if (error || !data) {
    return (
      <div
        role="alert"
        className="flex items-center justify-between gap-4 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300"
      >
        <span>
          {error ? "Failed to load dashboard metrics." : "Unable to load dashboard."}
        </span>
        <button
          type="button"
          onClick={() => refetch()}
          className="rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 dark:border-rose-800 dark:bg-rose-950 dark:text-rose-200"
        >
          Retry
        </button>
      </div>
    );
  }

  const criticalIssues =
    data.kpis.critical_issues ??
    data.validation_by_severity.find((v) => v.severity === "CRITICAL")?.count ??
    0;
  const pendingInvestigations = data.kpis.pending_investigations ?? 0;

  const qualityPillars = data.quality_breakdown
    ? [
        {
          label: "Completeness (25%)",
          score: data.quality_breakdown.completeness,
          detail: "Core HR fields populated across employee records",
        },
        {
          label: "Validity (30%)",
          score: data.quality_breakdown.validity,
          detail: "Employees passing format and business-rule checks",
        },
        {
          label: "Uniqueness (20%)",
          score: data.quality_breakdown.uniqueness,
          detail: "Employees free of intra-source duplicate IDs",
        },
        {
          label: "Consistency (25%)",
          score: data.quality_breakdown.consistency,
          detail: "Cross-system records aligned in latest reconciliation",
        },
      ]
    : [];

  const qualityHistory = data.quality_history ?? [];

  return (
    <div className="space-y-6">
      <OrganizationHeader summary={data} />

      {/* Executive KPI Cards */}
      <section aria-label="Executive KPIs">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          <ExecutiveMetricCard
            label="Overall Data Quality Score"
            value={`${data.kpis.data_quality_score}%`}
            description="Weighted 4-pillar index"
            to="/analytics"
            icon={CheckCircle2}
            tone={data.kpis.data_quality_score >= 90 ? "healthy" : "warning"}
          />
          <ExecutiveMetricCard
            label="Employees Monitored"
            value={data.kpis.total_employees.toLocaleString()}
            description="Ingested across HR sources"
            to="/employees"
            icon={Users}
            tone="neutral"
          />
          <ExecutiveMetricCard
            label="Total Discrepancies"
            value={data.kpis.reconciliation_mismatches.toLocaleString()}
            description="Open field & record findings"
            to="/reconciliation"
            icon={GitCompare}
            tone={data.kpis.reconciliation_mismatches > 0 ? "warning" : "healthy"}
          />
          <ExecutiveMetricCard
            label="Critical Issues"
            value={criticalIssues.toLocaleString()}
            description="Open CRITICAL rule violations"
            to="/validation"
            icon={ShieldAlert}
            tone={criticalIssues > 0 ? "critical" : "healthy"}
          />
          <ExecutiveMetricCard
            label="Pending Investigations"
            value={pendingInvestigations.toLocaleString()}
            description="Awaiting analyst review"
            to="/investigations"
            icon={Bot}
            tone="neutral"
          />
          <ExecutiveMetricCard
            label="Integration Health"
            value={`${data.kpis.connected_sources} / ${data.kpis.total_sources}`}
            description="Connected HRIS sources"
            to="/data-sources"
            icon={Database}
            tone={
              data.kpis.connected_sources === data.kpis.total_sources &&
              data.kpis.total_sources > 0
                ? "healthy"
                : "warning"
            }
          />
        </div>
      </section>

      {/* Data Quality Breakdown */}
      {data.quality_breakdown && (
        <section
          aria-label="Data quality breakdown"
          className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Enterprise Data Quality Breakdown
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {data.quality_breakdown.methodology}
              </p>
            </div>
            <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
              {data.quality_breakdown.overall_score}% Overall
            </span>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {qualityPillars.map((pillar) => (
              <div
                key={pillar.label}
                className="rounded-lg border border-slate-100 bg-slate-50 p-3.5 dark:border-slate-800 dark:bg-slate-950"
              >
                <div className="flex items-center justify-between text-xs font-medium">
                  <span className="text-slate-700 dark:text-slate-300">{pillar.label}</span>
                  <span className="font-semibold text-slate-900 dark:text-slate-100">
                    {pillar.score}%
                  </span>
                </div>
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                  <div
                    className="h-full rounded-full bg-indigo-600"
                    style={{ width: `${Math.min(100, Math.max(0, pillar.score))}%` }}
                  />
                </div>
                <p className="mt-2 text-[11px] text-slate-500 dark:text-slate-400">
                  {pillar.detail}
                </p>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Mutually Exclusive Reconciliation Overview */}
      <ReconciliationSummary reconciliation={data.latest_reconciliation} />

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Validation Failures by Severity
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Open rule violations grouped by severity level ({data.kpis.validation_failures.toLocaleString()} total)
              </p>
            </div>
            <Link
              to="/validation"
              className="text-xs font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
            >
              View rules
            </Link>
          </div>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.validation_by_severity}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="severity" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#4f46e5" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Discrepancy Category Breakdown
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Field-level ReconciliationResult findings by mismatch category
              </p>
            </div>
            <Link
              to="/reconciliation"
              className="text-xs font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
            >
              View mismatches
            </Link>
          </div>
          {data.mismatches_by_type.length === 0 ? (
            <div className="flex h-56 items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
              No unresolved discrepancy categories recorded.
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.mismatches_by_type}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis
                    dataKey="type"
                    tick={{ fontSize: 10 }}
                    tickFormatter={(v: string) => v.replace(/_/g, " ")}
                  />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Historical Data Quality Trend (Persisted Snapshots Only) */}
      <section
        aria-label="Data quality history"
        className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="mb-4 flex items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Persisted Data Quality History
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Historical overall quality snapshots recorded after reconciliation runs
            </p>
          </div>
          <Link
            to="/analytics"
            className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
          >
            Executive Analytics
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
        {qualityHistory.length < 2 ? (
          <div className="rounded-lg border border-dashed border-slate-200 p-4 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
            Insufficient historical snapshots ({qualityHistory.length} recorded) to plot a trend line. Run additional reconciliation cycles to build history.
          </div>
        ) : (
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={qualityHistory}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis
                  dataKey="recorded_at"
                  tick={{ fontSize: 11 }}
                  tickFormatter={(v: string) => new Date(v).toLocaleDateString()}
                />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Line
                  type="monotone"
                  dataKey="overall_score"
                  stroke="#4f46e5"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      {/* Evidence-Based AI Investigation Preview */}
      <InvestigationPreview
        investigations={data.recent_investigations}
        aiEnabled={data.ai_enabled}
      />

      {/* Integration Health & Recent Activities */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section
          aria-label="Integration health"
          className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="mb-4 flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Integration Health
            </h2>
            <Link
              to="/monitoring"
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
            >
              Monitoring
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
          {data.integration_health.length === 0 ? (
            <div className="text-xs text-slate-500 dark:text-slate-400">
              No HRIS data sources connected yet.
            </div>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.integration_health.map((src) => (
                <div
                  key={src.id}
                  className="flex items-start justify-between gap-3 py-3 first:pt-0 last:pb-0"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
                        {src.name}
                      </span>
                      {src.source_type === "ORACLE_FUSION_HCM" && (
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                          Synthetic / Mock Mode
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                      {src.source_type.replace(/_/g, " ")} •{" "}
                      {src.latest_records_processed.toLocaleString()} records last run
                      {src.latest_execution_status
                        ? ` • Last run: ${src.latest_execution_status}`
                        : ""}
                    </div>
                    {src.latest_error_message && (
                      <div className="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
                        {src.latest_error_message}
                      </div>
                    )}
                  </div>
                  <StatusBadge status={src.connection_status} />
                </div>
              ))}
            </div>
          )}
        </section>

        <section
          aria-label="Recent activities"
          className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="mb-4 flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Recent Activity
            </h2>
            <Link
              to="/monitoring"
              className="text-xs font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
            >
              Audit logs
            </Link>
          </div>
          {data.recent_activities.length === 0 ? (
            <div className="flex items-center gap-2 text-sm text-slate-500">
              <AlertTriangle className="h-4 w-4" aria-hidden="true" /> No recent activity logged.
            </div>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.recent_activities.map((act) => (
                <div
                  key={act.id}
                  className="flex items-start justify-between gap-3 py-2.5 first:pt-0 last:pb-0"
                >
                  <div>
                    <div className="text-xs font-semibold text-slate-800 dark:text-slate-200">
                      {act.action.replace(/_/g, " ")}
                    </div>
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      {act.resource_type} • by {act.actor}
                    </div>
                  </div>
                  <span className="shrink-0 text-[11px] text-slate-400">
                    {new Date(act.created_at).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
