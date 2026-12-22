import type { AuditCategory, AuditPage, AuditResult } from "../types/audit";
import { API_PREFIX, request } from "./api";

export const auditApi = {
  /** Read-only: the API has no way to create, change or delete audit records. */
  list: (investigationId: number, page: number, pageSize: number, filters: { result?: AuditResult; category?: AuditCategory } = {}) => {
    const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
    if (filters.result) params.set("result", filters.result);
    if (filters.category) params.set("category", filters.category);
    return request<AuditPage>(`${API_PREFIX}/investigations/${investigationId}/audit-logs?${params}`);
  },
};
