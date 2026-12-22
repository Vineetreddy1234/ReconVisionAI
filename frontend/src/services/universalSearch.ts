import type { PlatformCatalogResponse, UniversalSearchResponse } from "../types/universalSearch";
import { API_PREFIX, request } from "./api";

const SEARCH_TIMEOUT_MS = 180_000;

export const universalSearchApi = {
  platforms: () => request<PlatformCatalogResponse>(`${API_PREFIX}/platforms`),
  search: (username: string, connectors?: string[]) =>
    request<UniversalSearchResponse>(`${API_PREFIX}/universal-search`, {
      method: "POST",
      body: connectors ? { username, connectors } : { username },
      timeoutMs: SEARCH_TIMEOUT_MS,
    }),
};
