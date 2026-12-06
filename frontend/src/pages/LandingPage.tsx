import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Database,
  ExternalLink,
  FileText,
  GitBranch,
  Layers,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

const GITHUB_URL = "https://github.com/SudipBera083/hcm-intelligence";

const CAPABILITIES = [
  {
    title: "HR Data Normalization",
    description:
      "Ingests heterogeneous HR payloads into normalized Employee and effective-dated Assignment models.",
    icon: Database,
  },
  {
    title: "Employee Identity Matching",
    description:
      "Maps records across Source A and Source B into mutually exclusive EmployeeMatch buckets without double-counting.",
    icon: GitBranch,
  },
  {
    title: "Effective-Dated Validation",
    description:
      "Runs 18 deterministic rules (VAL-001 through VAL-018) across completeness, format, uniqueness, and HR business logic.",
    icon: CheckCircle2,
  },
  {
    title: "Two-Tier Reconciliation",
    description:
      "Separates employee-level parity (EmployeeMatch) from granular field discrepancies (ReconciliationResult).",
    icon: Layers,
  },
  {
    title: "Data Drift & 4-Pillar Scoring",
    description:
      "Tracks Completeness (25%), Validity (30%), Uniqueness (20%), and Consistency (25%) across persisted snapshots.",
    icon: Activity,
  },
  {
    title: "Evidence-First AI Investigation",
    description:
      "Gathers confirmed database facts first and falls back cleanly to deterministic-evidence-analyzer when GEMINI_API_KEY is unset.",
    icon: Sparkles,
  },
  {
    title: "Monitoring & Audit Reporting",
    description:
      "Provides execution/task telemetry, ReportLab executive PDFs, and formula-injection-protected CSV exports.",
    icon: FileText,
  },
];

const SCREENSHOTS = [
  {
    id: "dashboard",
    label: "Executive Dashboard",
    src: "/screenshots/executive-dashboard.png",
    caption:
      "Northstar Global Enterprises synthetic demo: 4-pillar quality score, integration health, and EmployeeMatch summary.",
  },
  {
    id: "demo",
    label: "Guided Demo Center",
    src: "/screenshots/demo-center.png",
    caption:
      "6-stage interactive evaluation workflow from Data Sources and Sync through Validation, Reconciliation, AI Investigation, and PDF export.",
  },
  {
    id: "validation",
    label: "Data Validation",
    src: "/screenshots/validation-results.png",
    caption:
      "Filterable VAL-001 through VAL-018 findings with severity badges and triage workflow.",
  },
  {
    id: "reconciliation",
    label: "Reconciliation",
    src: "/screenshots/reconciliation-results.png",
    caption:
      "Cross-system field-level discrepancy triage separating Source A vs. Source B values.",
  },
  {
    id: "investigation",
    label: "AI Investigation",
    src: "/screenshots/ai-investigation.png",
    caption:
      "Database-grounded root-cause investigation explicitly tagged with Deterministic Fallback (No Live LLM) when GEMINI_API_KEY is empty.",
  },
];

export function LandingPage() {
  const navigate = useNavigate();
  const [activeShot, setActiveShot] = useState(SCREENSHOTS[0]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur dark:border-slate-800 dark:bg-slate-900/90">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <BarChart3 className="h-5 w-5" />
            </div>
            <div>
              <span className="text-base font-semibold tracking-tight">
                HCM Intelligence
              </span>
              <span className="ml-2 hidden rounded bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700 sm:inline-block dark:bg-indigo-950 dark:text-indigo-300">
                Open-Source Control Plane
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <a
              href={GITHUB_URL}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              GitHub
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
            <button
              type="button"
              onClick={() => navigate("/login")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
            >
              Sign In
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-16 px-4 py-12 sm:px-6">
        <section className="grid gap-8 lg:grid-cols-12 lg:items-center">
          <div className="space-y-5 lg:col-span-7">
            <div className="inline-flex items-center gap-2 rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700 dark:border-indigo-900 dark:bg-indigo-950/60 dark:text-indigo-300">
              <ShieldCheck className="h-3.5 w-3.5" />
              Not an HRMS or Payroll Replacement — Built to Audit Data Integrity
            </div>
            <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
              Catch silent cross-system HR data drift before it corrupts payroll
              or compliance.
            </h1>
            <p className="text-sm leading-relaxed text-slate-600 sm:text-base dark:text-slate-300">
              Integration pipes verify that payloads transferred—not that Core
              HCM, regional HRIS, and payroll agree on employee status,
              compensation, and effective-dated assignments. HCM Intelligence
              provides a multi-tenant validation, two-tier reconciliation, and
              evidence-first investigation control plane.
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                type="button"
                onClick={() => navigate("/login")}
                className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-700"
              >
                Open Local Demo Workspace
                <ArrowRight className="h-4 w-4" />
              </button>
              <a
                href={`${GITHUB_URL}/blob/main/docs/FOUNDER_SHOWCASE.md`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                Read 3-Min Founder Showcase
                <ExternalLink className="h-4 w-4" />
              </a>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Genuine Engineering Evidence
            </h2>
            <ul className="mt-4 space-y-3 text-sm text-slate-700 dark:text-slate-300">
              <li className="flex items-start gap-2.5">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                <span>
                  <strong>20,000-employee synthetic demo</strong> (Northstar
                  Global Enterprises, <code>@example.test</code>)
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                <span>
                  <strong>153 backend tests</strong> (95% coverage) &amp;{" "}
                  <strong>82 Vitest frontend tests</strong>
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                <span>
                  <strong>9/9 Playwright E2E tests</strong> verifying login,
                  sync, validation, reconciliation, AI fallback &amp; PDF export
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                <span>
                  <strong>4 passing GitHub Actions workflows</strong> (CI,
                  PostgreSQL 16 + Redis 7 + Celery, Security Audit, Docker)
                </span>
              </li>
            </ul>
          </div>
        </section>

        <section className="space-y-6">
          <div>
            <h2 className="text-xl font-semibold tracking-tight">
              Core Capabilities
            </h2>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Implemented across Django/DRF, PostgreSQL, Redis/Celery, and
              React/TypeScript.
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {CAPABILITIES.map((cap) => {
              const Icon = cap.icon;
              return (
                <div
                  key={cap.title}
                  className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
                >
                  <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600 dark:bg-indigo-950 dark:text-indigo-300">
                    <Icon className="h-4 w-4" />
                  </div>
                  <h3 className="mt-3 text-sm font-semibold">{cap.title}</h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                    {cap.description}
                  </p>
                </div>
              );
            })}
          </div>
        </section>

        <section className="space-y-5">
          <div>
            <h2 className="text-xl font-semibold tracking-tight">
              Genuine Product Screenshots
            </h2>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Captured directly via Playwright from the local Northstar Global
              Enterprises synthetic demonstration.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            {SCREENSHOTS.map((shot) => (
              <button
                key={shot.id}
                type="button"
                onClick={() => setActiveShot(shot)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  activeShot.id === shot.id
                    ? "bg-indigo-600 text-white"
                    : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
                }`}
              >
                {shot.label}
              </button>
            ))}
          </div>

          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <img
              src={activeShot.src}
              alt={activeShot.label}
              className="w-full border-b border-slate-200 object-cover dark:border-slate-800"
            />
            <div className="px-4 py-3 text-xs text-slate-600 dark:text-slate-300">
              <strong>{activeShot.label}:</strong> {activeShot.caption}
            </div>
          </div>
        </section>

        <section className="grid gap-6 md:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-base font-semibold">
              Architecture &amp; Safety Controls
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
              React + TypeScript SPA communicates over JWT Bearer auth with a
              multi-tenant Django/DRF API (<code>OrganizationScopedMixin</code>,
              RBAC), backed by PostgreSQL 16 (SQLite in local dev), Redis 7, and
              Celery Workers/Beat with DB-enforced task idempotency (
              <code>409 Conflict</code> on duplicate active syncs) and SSRF-safe
              HMAC webhooks.
            </p>
            <div className="mt-4 flex flex-wrap gap-2 text-[11px] font-medium">
              <span className="rounded bg-slate-100 px-2 py-1 dark:bg-slate-800">
                ORACLE_HCM_ALLOW_LIVE=false
              </span>
              <span className="rounded bg-slate-100 px-2 py-1 dark:bg-slate-800">
                GEMINI_API_KEY=&quot;&quot; (Deterministic Fallback)
              </span>
              <span className="rounded bg-slate-100 px-2 py-1 dark:bg-slate-800">
                CSV Formula Neutralization
              </span>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-base font-semibold">
              Current Limitations &amp; Collaboration
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
              HCM Intelligence is an independent pre-commercial engineering
              project with zero paying customers, no public hosted SaaS URL, and
              synthetic data only. Live Oracle Fusion HCM pods, live Gemini
              synthesis, and async Celery offloading for &gt;100k-row scans are
              gated or planned.
            </p>
            <div className="mt-4 flex flex-wrap gap-3">
              <a
                href={`${GITHUB_URL}/blob/main/docs/EXTERNAL_EVALUATOR_GUIDE.md`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
              >
                10-Min Evaluator Guide
                <ExternalLink className="h-3 w-3" />
              </a>
              <a
                href={`${GITHUB_URL}/blob/main/docs/DAY_13_2_37_MARKET_VALIDATION.md`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
              >
                Market &amp; Competitive Analysis
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
