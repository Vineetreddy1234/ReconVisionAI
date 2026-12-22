// Mirrors backend/app/api/audit.py.

export type AuditResult = "SUCCESS" | "DENIED" | "FAILED";
export type AuditCategory = "authentication" | "investigation" | "osint" | "images" | "vision" | "evidence" | "correlation" | "reports";

export interface AuditEntry {
  id: number;
  occurred_at: string;
  /** A controlled action name, e.g. REPORT_DOWNLOADED. */
  action: string;
  result: AuditResult;
  resource_type: string | null;
  resource_id: number | null;
  /** Never another user's identity: "you", "another account" or "unauthenticated". */
  actor: "you" | "another account" | "unauthenticated";
  details: Record<string, unknown>;
}

export interface AuditPage {
  items: AuditEntry[];
  total: number;
  page: number;
  page_size: number;
}

export const AUDIT_CATEGORIES: Array<[AuditCategory, string]> = [
  ["investigation", "Investigation"],
  ["osint", "OSINT"],
  ["images", "Images"],
  ["vision", "Vision"],
  ["evidence", "Evidence"],
  ["correlation", "Correlation"],
  ["reports", "Reports"],
  ["authentication", "Authentication"],
];
