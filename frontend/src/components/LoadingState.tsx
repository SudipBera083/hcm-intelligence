export function LoadingState({ rows = 4 }: { rows?: number }) {
  return (
    <div
      role="status"
      aria-live="polite"
      aria-label="Loading content"
      className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
    >
      <span className="sr-only">Loading...</span>
      {Array.from({ length: rows }).map((_, idx) => (
        <div
          key={idx}
          aria-hidden="true"
          className="h-4 animate-pulse rounded bg-slate-200 dark:bg-slate-800"
          style={{ width: `${88 - idx * 8}%` }}
        />
      ))}
    </div>
  );
}
