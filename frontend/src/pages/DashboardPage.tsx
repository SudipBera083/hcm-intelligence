import { useEffect, useState } from "react";
import {
  AlertTriangle,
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
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiClient } from "../api/client";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import type { DashboardSummary } from "../types/api";

export function DashboardPage() {
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let mounted = true;
    apiClient
      .get<DashboardSummary>("/dashboard/summary/")
      .then((res) => {
        if (mounted) setData(res.data);
      })
      .catch(() => {
        if (mounted) setError("Failed to load dashboard metrics.");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  if (loading) return <LoadingState rows={6} />;

  if (error || !data) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
        {error || "Unable to load dashboard."}
      </div>
    );
  }

  const kpiCards = [
    {
      label: "Total Employee Records",
      value: data.kpis.total_employees.toLocaleString(),
      icon: Users,
      sub: "Across connected sources",
    },
    {
      label: "Connected Data Sources",
      value: `${data.kpis.connected_sources} / ${data.kpis.total_sources}`,
      icon: Database,
      sub: "Active HRIS integrations",
    },
    {
      label: "Validation Failures",
      value: data.kpis.validation_failures.toLocaleString(),
      icon: ShieldAlert,
      sub: "Open quality violations",
    },
    {
      label: "Reconciliation Mismatches",
      value: data.kpis.reconciliation_mismatches.toLocaleString(),
      icon: GitCompare,
      sub: "Cross-system discrepancies",
    },
    {
      label: "Data Quality Score",
      value: `${data.kpis.data_quality_score}%`,
      icon: CheckCircle2,
      sub: "Clean record ratio",
    },
  ];

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {kpiCards.map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.label}
              className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
                  {card.label}
                </span>
                <Icon className="h-4 w-4 text-slate-400" />
              </div>
              <div className="mt-2 text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
                {card.value}
              </div>
              <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                {card.sub}
              </div>
            </div>
          );
        })}
      </div>

      {/* Data Quality Breakdown */}
      {data.quality_breakdown && (
        <div className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Data Quality Score Breakdown
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {data.quality_breakdown.methodology}
              </p>
            </div>
            <span className="text-lg font-semibold text-indigo-600 dark:text-indigo-400">
              {data.quality_breakdown.overall_score}% Overall
            </span>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { label: "Completeness (25%)", score: data.quality_breakdown.completeness },
              { label: "Validity (30%)", score: data.quality_breakdown.validity },
              { label: "Uniqueness (20%)", score: data.quality_breakdown.uniqueness },
              { label: "Consistency (25%)", score: data.quality_breakdown.consistency },
            ].map((pillar) => (
              <div
                key={pillar.label}
                className="rounded-lg border border-slate-100 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950"
              >
                <div className="flex items-center justify-between text-xs font-medium">
                  <span className="text-slate-600 dark:text-slate-400">{pillar.label}</span>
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
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Validation Failures by Severity
          </h2>
          <p className="mb-4 text-xs text-slate-500 dark:text-slate-400">
            Open rule violations grouped by severity level
          </p>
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
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Reconciliation Mismatches by Type
          </h2>
          <p className="mb-4 text-xs text-slate-500 dark:text-slate-400">
            Unresolved cross-system record discrepancies
          </p>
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
        </div>
      </div>

      {/* Integration Health & Recent Activities */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-4 text-sm font-semibold text-slate-900 dark:text-slate-100">
            Integration Health
          </h2>
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {data.integration_health.map((src) => (
              <div
                key={src.id}
                className="flex items-center justify-between py-3 first:pt-0 last:pb-0"
              >
                <div>
                  <div className="text-sm font-medium text-slate-900 dark:text-slate-100">
                    {src.name}
                  </div>
                  <div className="text-xs text-slate-500 dark:text-slate-400">
                    {src.source_type.replace(/_/g, " ")} •{" "}
                    {src.latest_records_processed} records last run
                  </div>
                </div>
                <StatusBadge status={src.connection_status} />
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-4 text-sm font-semibold text-slate-900 dark:text-slate-100">
            Recent Activities
          </h2>
          {data.recent_activities.length === 0 ? (
            <div className="flex items-center gap-2 text-sm text-slate-500">
              <AlertTriangle className="h-4 w-4" /> No recent activity logged.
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
        </div>
      </div>
    </div>
  );
}
