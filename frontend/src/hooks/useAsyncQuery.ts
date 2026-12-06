import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type DependencyList,
} from "react";

interface UseAsyncQueryOptions {
  enabled?: boolean;
  keepPreviousData?: boolean;
  onError?: (err: unknown) => void;
}

export interface UseAsyncQueryResult<T> {
  data: T | null;
  loading: boolean;
  error: string;
  refetch: () => void;
}

function isAbortError(err: unknown): boolean {
  if (!err || typeof err !== "object") return false;
  const name = (err as { name?: string }).name;
  const code = (err as { code?: string }).code;
  return name === "AbortError" || name === "CanceledError" || code === "ERR_CANCELED";
}

export function useAsyncQuery<T>(
  queryFn: (signal: AbortSignal) => Promise<T>,
  deps: DependencyList = [],
  options: UseAsyncQueryOptions = {}
): UseAsyncQueryResult<T> {
  const { enabled = true, keepPreviousData = false, onError } = options;
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState<boolean>(enabled);
  const [error, setError] = useState<string>("");
  const [trigger, setTrigger] = useState(0);

  const queryFnRef = useRef(queryFn);
  const onErrorRef = useRef(onError);
  const dataRef = useRef<T | null>(null);
  const requestIdRef = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    queryFnRef.current = queryFn;
    onErrorRef.current = onError;
  });

  const refetch = useCallback(() => {
    setError("");
    if (!keepPreviousData || dataRef.current === null) {
      setLoading(true);
    }
    setTrigger((prev) => prev + 1);
  }, [keepPreviousData]);

  useEffect(() => {
    if (!enabled) {
      return;
    }

    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const requestId = ++requestIdRef.current;

    if (!keepPreviousData || dataRef.current === null) {
      Promise.resolve().then(() => {
        if (requestId === requestIdRef.current && !controller.signal.aborted) {
          setLoading(true);
        }
      });
    }

    queryFnRef
      .current(controller.signal)
      .then((result) => {
        if (requestId === requestIdRef.current && !controller.signal.aborted) {
          dataRef.current = result;
          setData(result);
          setError("");
        }
      })
      .catch((err: unknown) => {
        if (
          requestId === requestIdRef.current &&
          !controller.signal.aborted &&
          !isAbortError(err)
        ) {
          const message =
            err instanceof Error && err.message ? err.message : "Request failed.";
          setError(message);
          onErrorRef.current?.(err);
        }
      })
      .finally(() => {
        if (requestId === requestIdRef.current && !controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => {
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, keepPreviousData, trigger, ...deps]);

  return { data, loading: enabled ? loading : false, error, refetch };
}
