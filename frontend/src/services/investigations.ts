import type {
  Dashboard,
  Investigation,
  InvestigationCreate,
  InvestigationList,
  InvestigationUpdate,
} from "../types/investigation";
import { API_PREFIX, request } from "./api";

const BASE = `${API_PREFIX}/investigations`;

export const investigationsApi = {
  list: () => request<InvestigationList>(BASE),
  get: (id: number) => request<Investigation>(`${BASE}/${id}`),
  create: (data: InvestigationCreate) => request<Investigation>(BASE, { method: "POST", body: data }),
  update: (id: number, data: InvestigationUpdate) =>
    request<Investigation>(`${BASE}/${id}`, { method: "PATCH", body: data }),
  remove: (id: number) => request<void>(`${BASE}/${id}`, { method: "DELETE" }),
  /** Marks PENDING inputs READY for OSINT discovery. No external sources are queried. */
};

export const dashboardApi = {
  get: () => request<Dashboard>(`${API_PREFIX}/dashboard`),
};
