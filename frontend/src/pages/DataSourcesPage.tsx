import React, { useEffect, useState } from "react";
import { Database, Plus, RefreshCw, X } from "lucide-react";
import { apiClient } from "../api/client";
import { EmptyState } from "../components/EmptyState";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";
import type { DataSource, PaginatedResponse } from "../types/api";

export function DataSourcesPage() {
  const { addToast } = useToast();
  const [sources, setSources] = useState<DataSource[]>([]);
  const [loading, setLoading] = useState(true);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [syncingId, setSyncingId] = useState<string | null>(null);
  const [showModal, setShowModal] = useState(false);

  const [name, setName] = useState("");
  const [sourceType, setSourceType] = useState<DataSource["source_type"]>("MOCK_HRIS");
  const [baseUrl, setBaseUrl] = useState("");
  const [credentialEnvPrefix, setCredentialEnvPrefix] = useState("");

  const loadSources = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get<PaginatedResponse<DataSource>>("/data-sources/");
      setSources(res.data.results);
    } catch {
      addToast("Failed to load data sources.", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSources();
  }, []);

  const handleTestConnection = async (id: string) => {
    setTestingId(id);
    try {
      const res = await apiClient.post<{
        success: boolean;
        connection_status: string;
        message: string;
      }>(`/data-sources/${id}/test-connection/`);
      addToast(res.data.message, res.data.success ? "success" : "info");
      await loadSources();
    } catch {
      addToast("Connection test failed.", "error");
    } finally {
      setTestingId(null);
    }
  };

  const handleSync = async (id: string) => {
    setSyncingId(id);
    try {
      const res = await apiClient.post<{
        duplicate_prevented: boolean;
        task: { status: string; error_message?: string };
      }>(`/data-sources/${id}/sync-async/`);
      addToast(
        res.data.duplicate_prevented
          ? "Sync already running for this data source."
          : `Async sync ${res.data.task.status}.`,
        res.data.task.status === "COMPLETED" ? "success" : "info"
      );
      await loadSources();
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      if (status === 409) {
        addToast("A synchronization task is already in progress for this source.", "info");
      } else {
        addToast("Sync execution failed.", "error");
      }
    } finally {
      setSyncingId(null);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiClient.post("/data-sources/", {
        name,
        source_type: sourceType,
        base_url: baseUrl,
        auth_type: sourceType === "MOCK_HRIS" ? "NONE" : "ENV_CREDENTIALS",
        credential_env_prefix: credentialEnvPrefix,
      });
      addToast("Data source registered.", "success");
      setShowModal(false);
      setName("");
      setBaseUrl("");
      setCredentialEnvPrefix("");
      await loadSources();
    } catch {
      addToast("Could not register data source.", "error");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Connect HRIS systems using environment-referenced credentials. Secrets are never stored or exposed in API responses.
        </p>
        <button
          onClick={() => setShowModal(true)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-indigo-700"
        >
          <Plus className="h-4 w-4" />
          Register Data Source
        </button>
      </div>

      {loading ? (
        <LoadingState rows={4} />
      ) : sources.length === 0 ? (
        <EmptyState
          icon={Database}
          title="No data sources registered"
          description="Register a Mock HRIS, Generic REST API, or Oracle Fusion HCM connector to begin."
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {sources.map((src) => (
            <div
              key={src.id}
              className="flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                      {src.name}
                    </h3>
                    <div className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                      {src.source_type.replace(/_/g, " ")}
                    </div>
                  </div>
                  <StatusBadge status={src.connection_status} />
                </div>

                <dl className="mt-4 space-y-1.5 text-xs">
                  <div className="flex justify-between">
                    <dt className="text-slate-500 dark:text-slate-400">Mode</dt>
                    <dd className="font-medium uppercase text-slate-900 dark:text-slate-100">
                      {src.connection_mode || "mock"}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-500 dark:text-slate-400">Employees</dt>
                    <dd className="font-medium text-slate-900 dark:text-slate-100">
                      {src.employee_count}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-500 dark:text-slate-400">Last Sync</dt>
                    <dd className="font-medium text-slate-900 dark:text-slate-100">
                      {src.last_synced_at
                        ? new Date(src.last_synced_at).toLocaleString()
                        : "Never"}
                    </dd>
                  </div>
                  {src.last_execution && (
                    <div className="flex justify-between">
                      <dt className="text-slate-500 dark:text-slate-400">Last Run</dt>
                      <dd className="font-medium text-slate-900 dark:text-slate-100">
                        {src.last_execution.status} ({src.last_execution.records_extracted} ext)
                      </dd>
                    </div>
                  )}
                  {src.credential_env_prefix && (
                    <div className="flex justify-between">
                      <dt className="text-slate-500 dark:text-slate-400">Env Prefix</dt>
                      <dd className="font-mono text-slate-700 dark:text-slate-300">
                        {src.credential_env_prefix}_*
                      </dd>
                    </div>
                  )}
                </dl>
              </div>

              <div className="mt-5 flex gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                <button
                  onClick={() => handleTestConnection(src.id)}
                  disabled={testingId === src.id}
                  className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                >
                  <RefreshCw
                    className={`h-3.5 w-3.5 ${testingId === src.id ? "animate-spin" : ""}`}
                  />
                  {testingId === src.id ? "Testing..." : "Test"}
                </button>
                <button
                  onClick={() => handleSync(src.id)}
                  disabled={syncingId === src.id}
                  className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
                >
                  {syncingId === src.id ? "Syncing..." : "Sync Now"}
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                Register Data Source
              </h3>
              <button
                onClick={() => setShowModal(false)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="space-y-4">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                  Source Name
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g., Oracle Fusion HCM Production"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                  Connector Type
                </label>
                <select
                  value={sourceType}
                  onChange={(e) =>
                    setSourceType(e.target.value as DataSource["source_type"])
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value="MOCK_HRIS">Mock HRIS Connector</option>
                  <option value="GENERIC_REST">Generic REST API</option>
                  <option value="ORACLE_FUSION_HCM">Oracle Fusion HCM (Read-Only)</option>
                </select>
              </div>
              {sourceType !== "MOCK_HRIS" && (
                <>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                      Base URL (Optional for env-configured Oracle)
                    </label>
                    <input
                      type="url"
                      value={baseUrl}
                      onChange={(e) => setBaseUrl(e.target.value)}
                      placeholder="https://api.example.com"
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                      Credential Env Var Prefix
                    </label>
                    <input
                      type="text"
                      value={credentialEnvPrefix}
                      onChange={(e) => setCredentialEnvPrefix(e.target.value)}
                      placeholder="ORACLE_HCM"
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                </>
              )}
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700 dark:border-slate-700 dark:text-slate-300"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-indigo-700"
                >
                  Register
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
