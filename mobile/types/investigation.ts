// Mirrors backend/app/schemas/investigation.py (kept identical to frontend/src/types).

export const INVESTIGATION_STATUSES = ["DRAFT", "ACTIVE", "COMPLETED", "ARCHIVED"] as const;
export type InvestigationStatus = (typeof INVESTIGATION_STATUSES)[number];

export interface Investigation {
  id: number;
  name: string;
  description: string | null;
  status: InvestigationStatus;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface InvestigationList {
  items: Investigation[];
  total: number;
  limit: number;
  offset: number;
}

export interface InvestigationCreate {
  name: string;
  description?: string | null;
}

export interface InvestigationUpdate {
  name?: string;
  description?: string | null;
  status?: InvestigationStatus;
}

/** FAILED: the last discovery run got no usable answer from any source (retry is possible). */
export type InputStatus = "PENDING" | "READY" | "FAILED";

export interface InvestigationInput {
  id: number;
  input_type: "USERNAME" | "IMAGE";
  /** Canonical form: trimmed and lower-case. */
  input_value: string;
  status: InputStatus;
  created_at: string;
  processed_at: string | null;
}

/** The backend refuses changes to an investigation's content in these states (409); the web disables them too. */
export function isClosed(status: InvestigationStatus): boolean {
  return status === "COMPLETED" || status === "ARCHIVED";
}

/** GET /dashboard (backend/app/schemas/dashboard.py). */
export interface Dashboard {
  investigations: number;
  by_status: Record<InvestigationStatus, number>;
  usernames: number;
  profiles_found: number;
  images: number;
  faces: number;
  recent: Investigation[];
}
