import { type DependencyList, useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../services/api";
import { errorText } from "../utils/errors";
import { useApiResource } from "./useApiResource";

interface Page<T> {
  items: T[];
  total: number;
}

/**
 * A backend-paginated list: the first page through useApiResource (loading/error/refresh/de-duplication), further
 * pages on demand ("Load more", by offset). Reloading the first page drops the extra pages and local replacements,
 * so nothing stale outlives a refresh. `replace` swaps in an item the backend just returned (e.g. after a review).
 */
export function usePagedList<T extends { id: number }>(load: (offset: number) => Promise<Page<T>>, deps: DependencyList) {
  const first = useApiResource(() => load(0), deps);
  const latestLoad = useRef(load);
  useEffect(() => {
    latestLoad.current = load; // "Load more" uses the current filters
  });
  const [more, setMore] = useState<{ base: Page<T> | null; items: T[] }>({ base: null, items: [] });
  const [replaced, setReplaced] = useState<{ base: Page<T> | null; items: Map<number, T> }>({ base: null, items: new Map() });
  const [loadingMore, setLoadingMore] = useState(false);
  const [moreError, setMoreError] = useState<string | null>(null);
  const loadingMoreRef = useRef(false);

  const page = first.data;
  const extra = more.base === page ? more.items : [];
  const overrides = replaced.base === page ? replaced.items : null;
  const items = page ? [...page.items, ...extra].map((item) => overrides?.get(item.id) ?? item) : null;

  const loadMore = useCallback(async () => {
    if (!page || !items || loadingMoreRef.current || items.length >= page.total) return;
    loadingMoreRef.current = true;
    setLoadingMore(true);
    setMoreError(null);
    try {
      const next = await latestLoad.current(items.length);
      setMore((prev) => ({ base: page, items: [...(prev.base === page ? prev.items : []), ...next.items] }));
    } catch (err) {
      setMoreError(err instanceof ApiError ? err.message : errorText(err));
    } finally {
      loadingMoreRef.current = false;
      setLoadingMore(false);
    }
  }, [page, items]);

  const replace = useCallback(
    (item: T) => setReplaced((prev) => ({ base: page, items: new Map(prev.base === page ? prev.items : []).set(item.id, item) })),
    [page],
  );

  return {
    items,
    total: page?.total ?? 0,
    loading: first.loading,
    error: first.error,
    reload: first.reload,
    loadMore,
    loadingMore,
    moreError,
    hasMore: !!page && !!items && items.length < page.total,
    replace,
  };
}
