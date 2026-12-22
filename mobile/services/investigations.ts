import type { Dashboard, Investigation, InvestigationCreate, InvestigationList, InvestigationUpdate } from "../types/investigation";
import { API_PREFIX, request } from "./api";

const BASE = `${API_PREFIX}/investigations`;

/** Every investigation call (same routes as frontend/src/services). Ownership is enforced by the backend: another user's id is a 404. */
export const investigationsApi = {
  list: () => request<InvestigationList>(BASE),
  get: (id: number) => request<Investigation>(`${BASE}/${id}`),
  create: (data: InvestigationCreate) => request<Investigation>(BASE, { method: "POST", body: data }),
  update: (id: number, data: InvestigationUpdate) => request<Investigation>(`${BASE}/${id}`, { method: "PATCH", body: data }),
  remove: (id: number) => request<void>(`${BASE}/${id}`, { method: "DELETE" }),
};

export const dashboardApi = {
  get: () => request<Dashboard>(`${API_PREFIX}/dashboard`),
};

/** Route ids are untrusted text: only positive integers are requested at all. */
export function parseInvestigationId(raw: string | string[] | undefined): number | null {
  const value = Array.isArray(raw) ? raw[0] : raw;
  return value && /^[1-9]\d{0,15}$/.test(value) ? Number(value) : null;
}
