import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useAsyncMutation } from "./useAsyncMutation";
import { useAsyncQuery } from "./useAsyncQuery";

describe("useAsyncQuery", () => {
  it("handles initial loading, successful response, and refetch", async () => {
    let callCount = 0;
    const queryFn = vi.fn(async () => {
      callCount += 1;
      return `result-${callCount}`;
    });

    const { result } = renderHook(() => useAsyncQuery(queryFn, []));

    expect(result.current.loading).toBe(true);
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.data).toBe("result-1");
    expect(result.current.error).toBe("");

    act(() => {
      result.current.refetch();
    });

    await waitFor(() => expect(result.current.data).toBe("result-2"));
    expect(queryFn).toHaveBeenCalledTimes(2);
  });

  it("handles failed requests and invokes onError", async () => {
    const onError = vi.fn();
    const queryFn = vi.fn(async () => {
      throw new Error("Network failure");
    });

    const { result } = renderHook(() =>
      useAsyncQuery(queryFn, [], { onError })
    );

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.error).toBe("Network failure");
    expect(result.current.data).toBeNull();
    expect(onError).toHaveBeenCalledTimes(1);
  });

  it("aborts in-flight request on unmount", () => {
    let capturedSignal: AbortSignal | undefined;
    const queryFn = vi.fn((signal: AbortSignal) => {
      capturedSignal = signal;
      return new Promise<string>(() => {});
    });

    const { unmount } = renderHook(() => useAsyncQuery(queryFn, []));
    expect(capturedSignal?.aborted).toBe(false);

    unmount();
    expect(capturedSignal?.aborted).toBe(true);
  });

  it("prevents stale responses from overwriting newer data", async () => {
    const resolvers: Array<(val: string) => void> = [];
    const queryFn = vi.fn(
      () =>
        new Promise<string>((resolve) => {
          resolvers.push(resolve);
        })
    );

    const { result, rerender } = renderHook(
      ({ dep }: { dep: number }) => useAsyncQuery(queryFn, [dep]),
      { initialProps: { dep: 1 } }
    );

    rerender({ dep: 2 });

    await act(async () => {
      resolvers[1]("fresh-data");
    });
    await waitFor(() => expect(result.current.data).toBe("fresh-data"));

    // Resolve stale first request after second request already completed
    await act(async () => {
      resolvers[0]("stale-data");
    });
    expect(result.current.data).toBe("fresh-data");
  });
});

describe("useAsyncMutation", () => {
  it("prevents duplicate concurrent submissions and propagates errors", async () => {
    let resolveFn: ((val: string) => void) | undefined;
    const mutationFn = vi.fn(
      () =>
        new Promise<string>((resolve) => {
          resolveFn = resolve;
        })
    );

    const { result } = renderHook(() => useAsyncMutation(mutationFn));

    let firstPromise: Promise<string | undefined>;
    let secondResult: string | undefined;

    await act(async () => {
      firstPromise = result.current.execute();
      secondResult = await result.current.execute();
    });

    expect(secondResult).toBeUndefined();
    expect(mutationFn).toHaveBeenCalledTimes(1);
    expect(result.current.loading).toBe(true);

    await act(async () => {
      resolveFn?.("done");
      await firstPromise;
    });

    expect(result.current.loading).toBe(false);

    const failingMutation = vi.fn(async () => {
      throw new Error("Bad input");
    });
    const { result: errResult } = renderHook(() =>
      useAsyncMutation(failingMutation)
    );

    await act(async () => {
      await expect(errResult.current.execute()).rejects.toThrow("Bad input");
    });
    expect(errResult.current.error).toBe("Bad input");

    act(() => {
      errResult.current.reset();
    });
    expect(errResult.current.error).toBe("");
  });
});
