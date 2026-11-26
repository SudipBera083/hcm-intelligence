export function LoadingState({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
      {Array.from({ length: rows }).map((_, idx) => (
        <div
          key={idx}
          className="h-4 animate-pulse rounded bg-slate-200 dark:bg-slate-800"
          style={{ width: `${88 - idx * 8}%` }}
        />
      ))}
    </div>
  );
}
