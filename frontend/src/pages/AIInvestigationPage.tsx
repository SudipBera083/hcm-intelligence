import React, { useState } from "react";
import { Bot } from "lucide-react";
import { createInvestigation, listInvestigations } from "../api/quality";
import { EmptyState } from "../components/EmptyState";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";
import { useAsyncMutation } from "../hooks/useAsyncMutation";
import { useAsyncQuery } from "../hooks/useAsyncQuery";

export function AIInvestigationPage() {
  const { addToast } = useToast();
  const [title, setTitle] = useState("");
  const [targetId, setTargetId] = useState("");
  const [issueType, setIssueType] = useState("GENERAL");
  const [promptSummary, setPromptSummary] = useState("");

  const { data, loading, refetch } = useAsyncQuery(
    (signal) => listInvestigations(signal),
    [],
    {
      keepPreviousData: true,
      onError: () => addToast("Failed to load investigations.", "error"),
    }
  );
  const items = data?.results ?? [];

  const investigateMutation = useAsyncMutation(createInvestigation);
  const submitting = investigateMutation.loading;

  const handleInvestigate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await investigateMutation.execute({
        title,
        target_id: targetId,
        issue_type: issueType,
        prompt_summary: promptSummary,
        target_type: targetId ? "RECONCILIATION_RESULT" : "GENERAL",
      });
      if (!res) return;
      addToast(
        res.status === "AI_DISABLED"
          ? "Deterministic evidence analysis completed (Gemini API key not configured)."
          : "AI investigation completed.",
        "info"
      );
      setTitle("");
      setTargetId("");
      setIssueType("GENERAL");
      setPromptSummary("");
      refetch();
    } catch {
      addToast("Failed to run investigation.", "error");
    }
  };

  return (
    <div className="space-y-6">
      <form
        onSubmit={handleInvestigate}
        className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="flex items-center gap-2 text-sm font-semibold">
          <Bot className="h-4 w-4 text-indigo-600" />
          New Read-Only AI Investigation
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <input
            type="text"
            required
            aria-label="Investigation title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Investigation title (e.g., Salary mismatch for EMP-1002)"
            className="sm:col-span-2 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            type="text"
            aria-label="Employee ID"
            value={targetId}
            onChange={(e) => setTargetId(e.target.value)}
            placeholder="Employee ID (e.g., EMP-1011)"
            className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <select
            aria-label="Issue type"
            value={issueType}
            onChange={(e) => setIssueType(e.target.value)}
            className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="GENERAL">Auto-Detect Issue Type</option>
            <option value="SALARY_MISMATCH">Salary Mismatch</option>
            <option value="EMPLOYMENT_STATUS_MISMATCH">Employment Status Mismatch</option>
            <option value="MISSING_EMPLOYEE">Missing Employee</option>
            <option value="DUPLICATE_EMPLOYEE">Duplicate Employee</option>
            <option value="INVALID_EMPLOYEE_INFO">Invalid Employee Info</option>
            <option value="EFFECTIVE_DATE_MISMATCH">Effective-Date Mismatch</option>
            <option value="ASSIGNMENT_MISMATCH">Assignment Mismatch</option>
            <option value="INTEGRATION_FAILURE">Integration Failure</option>
          </select>
        </div>
        <textarea
          rows={2}
          required
          aria-label="Problem summary"
          value={promptSummary}
          onChange={(e) => setPromptSummary(e.target.value)}
          placeholder="Describe the validation failure or integration discrepancy..."
          className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
        />
        <button
          type="submit"
          disabled={submitting}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {submitting ? "Analyzing..." : "Run Investigation"}
        </button>
      </form>

      {loading ? (
        <LoadingState rows={4} />
      ) : items.length === 0 ? (
        <EmptyState
          icon={Bot}
          title="No AI investigations yet"
          description="Submit an investigation above to analyze validation failures or cross-system discrepancies."
        />
      ) : (
        <div className="space-y-4">
          {items.map((inv) => (
            <div
              key={inv.id}
              className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold">{inv.title}</h3>
                  <span className="text-[11px] text-slate-400">
                    {inv.issue_type.replace(/_/g, " ")} • Model:{" "}
                    {inv.model_used || "deterministic-evidence-analyzer"}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={inv.severity || "MEDIUM"} />
                  <span className="rounded border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:border-slate-700 dark:text-slate-300">
                    Confidence: {inv.confidence || "MEDIUM"}
                  </span>
                  <StatusBadge status={inv.status} />
                </div>
              </div>
              <p className="mt-2 text-xs text-slate-600 dark:text-slate-300">
                {inv.investigation_summary || inv.prompt_summary}
              </p>
              <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
                <div className="rounded-md bg-slate-50 p-3 text-xs dark:bg-slate-800/60">
                  <div className="mb-1 font-semibold text-emerald-700 dark:text-emerald-400">
                    Confirmed Facts
                  </div>
                  <ul className="list-disc space-y-1 pl-4">
                    {inv.confirmed_facts_json.map((f, i) => (
                      <li key={i}>{f}</li>
                    ))}
                  </ul>
                </div>
                <div className="rounded-md bg-slate-50 p-3 text-xs dark:bg-slate-800/60">
                  <div className="mb-1 font-semibold text-amber-700 dark:text-amber-400">
                    Possible Causes
                  </div>
                  <ul className="list-disc space-y-1 pl-4">
                    {inv.possible_causes_json.map((c, i) => (
                      <li key={i}>{c}</li>
                    ))}
                  </ul>
                </div>
                <div className="rounded-md bg-slate-50 p-3 text-xs dark:bg-slate-800/60">
                  <div className="mb-1 font-semibold text-indigo-700 dark:text-indigo-400">
                    Recommended Actions (Read-Only)
                  </div>
                  <ul className="list-disc space-y-1 pl-4">
                    {(inv.recommended_actions_json || []).map((a, i) => (
                      <li key={i}>{a}</li>
                    ))}
                  </ul>
                </div>
                <div className="rounded-md bg-slate-50 p-3 text-xs dark:bg-slate-800/60">
                  <div className="mb-1 font-semibold text-slate-700 dark:text-slate-300">
                    Evidence References
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {(inv.evidence_references_json || []).length === 0 ? (
                      <span className="text-slate-400">None</span>
                    ) : (
                      inv.evidence_references_json.map((ref, i) => (
                        <span
                          key={i}
                          className="rounded bg-slate-200 px-1.5 py-0.5 font-mono text-[11px] dark:bg-slate-700"
                        >
                          {ref}
                        </span>
                      ))
                    )}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
