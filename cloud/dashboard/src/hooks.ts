import { useEffect, useState } from "react";

interface AsyncState<T> {
  data: T | null;
  error: Error | null;
  loading: boolean;
}

// Minimal fetch-on-mount hook. For a larger app prefer TanStack Query; this
// keeps the dashboard dependency-light while still handling loading/error.
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []): AsyncState<T> {
  const [state, setState] = useState<AsyncState<T>>({ data: null, error: null, loading: true });
  useEffect(() => {
    let active = true;
    // Keep the previous data visible while refetching so the table does not
    // unmount (which would drop focus) on a dependency-driven reload.
    setState((prev) => ({ ...prev, loading: true, error: null }));
    fn().then(
      (data) => {
        if (active) setState({ data, error: null, loading: false });
      },
      (err: unknown) => {
        if (active) {
          const error = err instanceof Error ? err : new Error(String(err));
          setState((prev) => ({ data: prev.data, error, loading: false }));
        }
      },
    );
    return () => {
      active = false;
    };
    // `fn` is intentionally excluded: callers pass a fresh inline closure each
    // render, and `deps` already carries the real inputs. Including it would
    // refetch on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return state;
}
