import { useCallback, useEffect, useRef, useState } from "react";

export interface UseAsyncMutationResult<TArgs extends unknown[], TResult> {
  loading: boolean;
  error: string;
  execute: (...args: TArgs) => Promise<TResult | undefined>;
  reset: () => void;
}

export function useAsyncMutation<TArgs extends unknown[], TResult>(
  mutationFn: (...args: TArgs) => Promise<TResult>
): UseAsyncMutationResult<TArgs, TResult> {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const inFlightRef = useRef(false);
  const mutationFnRef = useRef(mutationFn);

  useEffect(() => {
    mutationFnRef.current = mutationFn;
  });

  const execute = useCallback(
    async (...args: TArgs): Promise<TResult | undefined> => {
      if (inFlightRef.current) {
        return undefined;
      }
      inFlightRef.current = true;
      setLoading(true);
      setError("");
      try {
        return await mutationFnRef.current(...args);
      } catch (err: unknown) {
        const message =
          err instanceof Error && err.message ? err.message : "Mutation failed.";
        setError(message);
        throw err;
      } finally {
        inFlightRef.current = false;
        setLoading(false);
      }
    },
    []
  );

  const reset = useCallback(() => {
    setError("");
  }, []);

  return { loading, error, execute, reset };
}
