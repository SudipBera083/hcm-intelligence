import { useState } from "react";
import {
  AlertOctagon,
  CheckCircle2,
  Clock,
  GitCompare,
  ShieldAlert,
  TrendingUp,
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
import { listDataSources } from "../api/integrations";
import { getExecutiveAnalytics } from "../api/quality";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import { useAsyncQuery } from "../hooks/useAsyncQuery";
import type { ExecutiveAnalyticsParams } from "../types/api";

export function ExecutiveAnalyticsPage() {
  const [dataSource, setDataSource] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  const { data: sourcesData } = useAsyncQuery(
    (signal) => listDataSources(signal),
    []
  );
  const sources = sourcesData?.results ?? [];

  const { data, loading, error, refetch } = useAsyncQuery(
    (signal) => {
      const params: ExecutiveAnalyticsParams = {};
      if (dataSource) params.data_source = dataSource;
      if (startDate) params.start_date = startDate;
      if (endDate) params.end_date = endDate;
      return getExecutiveAnalytics(params, signal);
    },
    [dataSource, startDate, endDate],
    { keepPreviousData: true }
  );

  if (loading) return <LoadingState rows={6} />;

  if (error || !data) {
    return (
      <div className="flex items-center justify-between gap-4 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
        <span>
          {error ? "Failed to load executive analytics." : "Unable to load executive analytics."}
        </span>
        <button
          type="button"
          onClick={() => refetch()}
          className="rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100 dark:border-rose-800 dark:bg-rose-950 dark:text-rose-200 dark:hover:bg-rose-900"
        >
          Retry
        </button>
      </div>
    );
  }

  const kpis = [
    { label: "Data Quality Score", value: `${data.kpis.overall_data_quality_score}%`, icon: CheckCircle2 },
    { label: "Integration Reliability", value: `${data.kpis.integration_reliability_score}%`, icon: TrendingUp },
    { label: "Open Critical Issues", value: data.kpis.open_critical_issues, icon: ShieldAlert },
    { label: "Unresolved Discrepancies", value: data.kpis.unresolved_discrepancies, icon: GitCompare },
    { label: "SLA Compliance", value: `${data.kpis.sla_compliance_percentage}%`, icon: Clock },
  ];

  return (
    <div className="space-y-6">
      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3.5 text-xs dark:border-slate-800 dark:bg-slate-900">
        <select
          value={dataSource}
          onChange={(e) => setDataSource(e.target.value)}
          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="">All Data Sources</option>
          {sources.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        <input
          type="date"
          value={startDate}
          onChange={(e) => setStartDate(e.target.value)}
          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-950"
        />
        <span className="text-slate-400">to</span>
        <input
          type="date"
          value={endDate}
          onChange={(e) => setEndDate(e.target.value)}
          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-950"
        />
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {kpis.map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.label}
              className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>{card.label}</span>
                <Icon className="h-4 w-4 text-slate-400" />
              </div>
              <div className="mt-2 text-2xl font-semibold text-slate-900 dark:text-slate-100">
                {card.value}
              </div>
            </div>
          );
        })}
      </div>

      {/* Trends & Failure Categories */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-3 text-sm font-semibold">Historical Data Quality Trend</h3>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.historical_quality_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Line type="monotone" dataKey="overall_score" stroke="#4f46e5" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-3 text-sm font-semibold">Integration Success Trend (%)</h3>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.integration_analytics.success_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="success_rate" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-3 text-sm font-semibold">Top Recurring Failure Categories</h3>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.root_cause_analytics.by_category}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="category" tick={{ fontSize: 10 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Highest-Risk Discrepancies */}
      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-3 text-sm font-semibold dark:border-slate-800">
          <AlertOctagon className="h-4 w-4 text-rose-500" />
          Highest-Risk Discrepancies (Transparent Scoring)
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Employee</th>
                <th className="px-4 py-2.5">Field</th>
                <th className="px-4 py-2.5">Sources</th>
                <th className="px-4 py-2.5">Severity</th>
                <th className="px-4 py-2.5">Risk Score</th>
                <th className="px-4 py-2.5">Score Explanation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.highest_risk_discrepancies.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                    No open or recurring drift discrepancies detected.
                  </td>
                </tr>
              ) : (
                data.highest_risk_discrepancies.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-2.5 font-mono font-medium">{r.employee_identifier}</td>
                    <td className="px-4 py-2.5 font-mono">{r.affected_field}</td>
                    <td className="px-4 py-2.5">{r.sources}</td>
                    <td className="px-4 py-2.5">
                      <StatusBadge status={r.severity} />
                    </td>
                    <td className="px-4 py-2.5 font-semibold text-rose-600 dark:text-rose-400">
                      {r.risk_score} / 100
                    </td>
                    <td className="px-4 py-2.5 text-slate-500">{r.score_explanation}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
