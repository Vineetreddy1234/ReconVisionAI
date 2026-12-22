import { type DependencyList, useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../services/api";

export interface Resource<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => Promise<void>;
  setData: (data: T) => void;
}

/**
 * Load one API resource; re-runs when `deps` change and ignores responses that arrive after unmount.
 * A failed reload keeps the data already shown (offline, server hiccup) next to the error.
 * reload() while a request is in flight joins it instead of sending a duplicate.
 * Data belongs to the `deps` it was loaded for: when they change (another investigation, other filters) the previous
 * data is never shown for the new ones, so a 404 for another id can't appear next to the last investigation's data.
 */
export function useApiResource<T>(load: () => Promise<T>, deps: DependencyList): Resource<T> {
  const [loaded, setLoaded] = useState<{ load: () => Promise<T>; data: T } | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const inFlight = useRef<{ load: () => Promise<T>; promise: Promise<void> } | null>(null);
  const mounted = useRef(true);

  // Callers list the inputs of `load` in `deps` (like useEffect), so a new closure each render is fine.
  const stableLoad = useCallback(load, deps);
  const data = loaded && loaded.load === stableLoad ? loaded.data : null;
  const setData = useCallback((value: T) => setLoaded({ load: stableLoad, data: value }), [stableLoad]);

  const run = useCallback(() => {
    if (inFlight.current?.load === stableLoad) return inFlight.current.promise;
    const isCurrent = () => mounted.current && inFlight.current?.load === stableLoad;
    setLoading(true);
    setError(null);
    const promise = (async () => {
      try {
        const result = await stableLoad();
        if (isCurrent()) setLoaded({ load: stableLoad, data: result });
      } catch (err) {
        if (isCurrent()) setError(err instanceof ApiError ? err : new ApiError("Something went wrong.", 0, "unknown"));
      } finally {
        if (isCurrent()) {
          setLoading(false);
          inFlight.current = null;
        }
      }
    })();
    inFlight.current = { load: stableLoad, promise };
    return promise;
  }, [stableLoad]);

  useEffect(() => {
    mounted.current = true;
    void run();
    return () => {
      mounted.current = false;
      inFlight.current = null;
    };
  }, [run]);

  return { data, error, loading, reload: run, setData };
}
