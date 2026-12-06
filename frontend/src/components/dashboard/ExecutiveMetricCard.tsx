import type { ComponentType } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight } from "lucide-react";

type Tone = "neutral" | "healthy" | "warning" | "critical";

interface ExecutiveMetricCardProps {
  label: string;
  value: string;
  description: string;
  to: string;
  icon: ComponentType<{ className?: string }>;
  tone?: Tone;
}

const TONE_BADGE: Record<Tone, string> = {
  neutral: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
  healthy: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300",
  warning: "bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300",
  critical: "bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300",
};

export function ExecutiveMetricCard({
  label,
  value,
  description,
  to,
  icon: Icon,
  tone = "neutral",
}: ExecutiveMetricCardProps) {
  return (
    <Link
      to={to}
      className="group flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-4 transition-colors hover:border-indigo-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-indigo-700"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
          {label}
        </span>
        <span className={`rounded-md p-1.5 ${TONE_BADGE[tone]}`}>
          <Icon className="h-3.5 w-3.5" aria-hidden="true" />
        </span>
      </div>
      <div className="mt-2 flex items-baseline justify-between gap-2">
        <span className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
          {value}
        </span>
        <ArrowUpRight
          className="h-4 w-4 text-slate-300 transition-colors group-hover:text-indigo-500 dark:text-slate-600"
          aria-hidden="true"
        />
      </div>
      <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
        {description}
      </div>
    </Link>
  );
}
