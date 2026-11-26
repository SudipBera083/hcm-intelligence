import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, Search, Users, X } from "lucide-react";
import { apiClient } from "../api/client";
import { EmptyState } from "../components/EmptyState";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";
import type {
  DataSource,
  EmployeeDetail,
  EmployeeRecord,
  PaginatedResponse,
} from "../types/api";

export function EmployeesPage() {
  const { addToast } = useToast();
  const [employees, setEmployees] = useState<EmployeeRecord[]>([]);
  const [sources, setSources] = useState<DataSource[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<EmployeeDetail | null>(null);

  useEffect(() => {
    apiClient
      .get<PaginatedResponse<DataSource>>("/data-sources/")
      .then((res) => setSources(res.data.results))
      .catch(() => {});
  }, []);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    const params: Record<string, string | number> = { page };
    if (search.trim()) params.search = search.trim();
    if (sourceFilter) params.data_source = sourceFilter;
    if (statusFilter) params.employment_status = statusFilter;

    apiClient
      .get<PaginatedResponse<EmployeeRecord>>("/employees/", { params })
      .then((res) => {
        if (mounted) {
          setEmployees(res.data.results);
          setTotalCount(res.data.count);
        }
      })
      .catch(() => {
        if (mounted) addToast("Failed to fetch employee records.", "error");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, [page, search, sourceFilter, statusFilter]);

  const openDetail = async (id: string) => {
    try {
      const res = await apiClient.get<EmployeeDetail>(`/employees/${id}/`);
      setSelected(res.data);
    } catch {
      addToast("Failed to load employee details.", "error");
    }
  };

  const totalPages = Math.max(1, Math.ceil(totalCount / 20));

  return (
    <div className="space-y-4">
      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
        <div className="relative min-w-[220px] flex-1">
          <Search className="absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search by employee ID, name, email, department..."
            className="w-full rounded-lg border border-slate-200 bg-slate-50 py-1.5 pr-3 pl-9 text-sm focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950"
          />
        </div>

        <select
          value={sourceFilter}
          onChange={(e) => {
            setSourceFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="">All Sources</option>
          {sources.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>

        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="">All Statuses</option>
          <option value="ACTIVE">ACTIVE</option>
          <option value="ON_LEAVE">ON_LEAVE</option>
          <option value="TERMINATED">TERMINATED</option>
          <option value="PENDING_UNKNOWN">PENDING_UNKNOWN</option>
        </select>
      </div>

      {loading ? (
        <LoadingState rows={6} />
      ) : employees.length === 0 ? (
        <EmptyState
          icon={Users}
          title="No employee records match your filters"
          description="Try clearing your search query or selecting a different data source."
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-3">Employee ID</th>
                  <th className="px-4 py-3">Name</th>
                  <th className="px-4 py-3">Email</th>
                  <th className="px-4 py-3">Department</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Issues</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {employees.map((emp) => (
                  <tr
                    key={emp.id}
                    onClick={() => openDetail(emp.id)}
                    className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/50"
                  >
                    <td className="px-4 py-3 font-mono text-xs font-medium text-slate-900 dark:text-slate-100">
                      {emp.employee_number || (
                        <span className="text-rose-500">MISSING ({emp.external_record_id})</span>
                      )}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-900 dark:text-slate-100">
                      {emp.full_name || <span className="text-rose-500">Unnamed</span>}
                    </td>
                    <td className="px-4 py-3 text-slate-600 dark:text-slate-300">
                      {emp.email || "—"}
                    </td>
                    <td className="px-4 py-3 text-slate-600 dark:text-slate-300">
                      {emp.department || "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 dark:text-slate-300">
                      {emp.data_source_name}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={emp.employment_status || "UNKNOWN"} />
                    </td>
                    <td className="px-4 py-3">
                      {emp.open_validation_issues > 0 ? (
                        <span className="inline-flex items-center rounded-md bg-rose-50 px-2 py-0.5 text-xs font-medium text-rose-700 dark:bg-rose-950/60 dark:text-rose-300">
                          {emp.open_validation_issues} open
                        </span>
                      ) : (
                        <span className="text-xs text-slate-400">0</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-500 dark:border-slate-800">
            <span>
              Showing {employees.length} of {totalCount} records
            </span>
            <div className="flex items-center gap-2">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="rounded border border-slate-200 p-1 disabled:opacity-40 dark:border-slate-700"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <span>
                Page {page} of {totalPages}
              </span>
              <button
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded border border-slate-200 p-1 disabled:opacity-40 dark:border-slate-700"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Detail Modal */}
      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/50">
          <div className="h-full w-full max-w-lg overflow-y-auto bg-white p-6 shadow-xl dark:bg-slate-900">
            <div className="mb-5 flex items-start justify-between border-b border-slate-200 pb-4 dark:border-slate-800">
              <div>
                <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  {selected.full_name || "Unnamed Record"}
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {selected.employee_number || selected.external_record_id} •{" "}
                  {selected.data_source_name}
                </p>
              </div>
              <button
                onClick={() => setSelected(null)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-6 text-sm">
              <dl className="grid grid-cols-2 gap-3 rounded-lg bg-slate-50 p-4 text-xs dark:bg-slate-800/50">
                <div>
                  <dt className="text-slate-500">Email</dt>
                  <dd className="mt-0.5 font-medium">{selected.email || "—"}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Department</dt>
                  <dd className="mt-0.5 font-medium">{selected.department || "—"}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Hire Date</dt>
                  <dd className="mt-0.5 font-medium">{selected.hire_date || "Missing"}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Salary</dt>
                  <dd className="mt-0.5 font-medium">
                    {selected.salary_amount
                      ? `${selected.salary_amount} ${selected.salary_currency}`
                      : "Missing"}
                  </dd>
                </div>
              </dl>

              <div>
                <h4 className="mb-2 text-xs font-semibold tracking-wider text-slate-500 uppercase">
                  Validation Issues ({selected.validation_results.length})
                </h4>
                {selected.validation_results.length === 0 ? (
                  <p className="text-xs text-slate-500">No validation failures.</p>
                ) : (
                  <div className="space-y-2">
                    {selected.validation_results.map((vr) => (
                      <div
                        key={vr.id}
                        className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold">
                            {vr.rule_code}: {vr.rule_name}
                          </span>
                          <StatusBadge status={vr.severity} />
                        </div>
                        <p className="mt-1 text-slate-600 dark:text-slate-400">
                          {vr.error_description}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <h4 className="mb-2 text-xs font-semibold tracking-wider text-slate-500 uppercase">
                  Assignments ({selected.assignments.length})
                </h4>
                {selected.assignments.length === 0 ? (
                  <p className="text-xs text-slate-500">No assignments recorded.</p>
                ) : (
                  <div className="space-y-2">
                    {selected.assignments.map((asg) => (
                      <div
                        key={asg.id}
                        className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-medium">{asg.job_title}</span>
                          <StatusBadge status={asg.assignment_status} />
                        </div>
                        <div className="mt-1 text-slate-500">
                          {asg.assignment_number} • {asg.location}
                          {asg.legal_employer ? ` • ${asg.legal_employer}` : ""}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
