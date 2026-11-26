import { useEffect, useState } from "react";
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
import { apiClient } from "../api/client";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import type { DataSource, PaginatedResponse } from "../types/api";

interface ExecutiveAnalyticsPayload {
  kpis: {
    overall_data_quality_score: number;
    integration_reliability_score: number;
    open_critical_issues: number;
    unresolved_discrepancies: number;
    sla_compliance_percentage: number;
  };
  data_quality: {
    total_employees: number;
    valid_employees: number;
    invalid_employees: number;
    duplicate_employees: number;
    missing_employees: number;
  };
  integration_analytics: {
    total_executions: number;
    successful_executions: number;
    failed_executions: number;
    partial_executions: number;
    avg_duration_ms: number;
    success_trend: Array<{ date: string; success_rate: number; total: number }>;
  };
  sla_monitoring: {
    total_policies: number;
    compliant_policies: number;
    sla_compliance_percentage: number;
    policies: Array<{
      policy_id: string;
      data_source: string;
      configured_thresholds: {
        max_duration_ms: number;
        max_sync_interval_hours: number;
        max_failure_rate_pct: number;
      };
      observed_performance: {
        avg_duration_ms: number;
        failure_rate_pct: number;
      };
      is_compliant: boolean;
      violations: string[];
    }>;
  };
  root_cause_analytics: {
    by_category: Array<{ category: string; count: number }>;
  };
  highest_risk_discrepancies: Array<{
    id: string;
    employee_identifier: string;
    affected_field: string;
    mismatch_type: string;
    sources: string;
    status: string;
    severity: string;
    occurrence_count: number;
    risk_score: number;
    score_explanation: string;
  }>;
  historical_quality_trend: Array<{
    date: string;
    overall_score: number;
  }>;
}

export function ExecutiveAnalyticsPage() {
  const [data, setData] = useState<ExecutiveAnalyticsPayload | null>(null);
  const [sources, setSources] = useState<DataSource[]>([]);
  const [dataSource, setDataSource] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiClient
      .get<PaginatedResponse<DataSource>>("/data-sources/")
      .then((res) => setSources(res.data.results))
      .catch(() => {});
  }, []);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    const params: Record<string, string> = {};
    if (dataSource) params.data_source = dataSource;
    if (startDate) params.start_date = startDate;
    if (endDate) params.end_date = endDate;

    apiClient
      .get<ExecutiveAnalyticsPayload>("/analytics/executive/", { params })
      .then((res) => {
        if (mounted) setData(res.data);
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [dataSource, startDate, endDate]);

  if (loading || !data) return <LoadingState rows={6} />;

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
