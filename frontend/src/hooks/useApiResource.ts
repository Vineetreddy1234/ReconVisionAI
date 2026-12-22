import { type DependencyList, useCallback, useEffect, useState } from "react";

import { ApiError } from "../services/api";

export interface ApiResource<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => Promise<void>;
  setData: (data: T) => void;
}

/** Load one API resource; re-runs when `deps` change and ignores responses that arrive after unmount. */
export function useApiResource<T>(load: () => Promise<T>, deps: DependencyList): ApiResource<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);

  // Callers list the inputs of `load` in `deps` (like useEffect), so a new closure each render is fine.
  const stableLoad = useCallback(load, deps);

  const run = useCallback(
    async (isCurrent: () => boolean = () => true) => {
      setLoading(true);
      setError(null);
      try {
        const result = await stableLoad();
        if (isCurrent()) setData(result);
      } catch (err) {
        if (isCurrent()) setError(err instanceof ApiError ? err : new ApiError("Unexpected error", -1));
      } finally {
        if (isCurrent()) setLoading(false);
      }
    },
    [stableLoad],
  );

  useEffect(() => {
    let current = true;
    void run(() => current);
    return () => {
      current = false;
    };
  }, [run]);

  const reload = useCallback(() => run(), [run]);

  return { data, error, loading, reload, setData };
}
