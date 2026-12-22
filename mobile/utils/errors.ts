import type { ApiErrorBody } from "../types/api";

/** What went wrong, in terms a screen can act on (not raw HTTP). */
export type ApiErrorKind =
  | "network" // the backend could not be reached (offline, wrong URL, timeout)
  | "config" // no backend URL configured for this build
  | "unauthorized" // 401: missing/expired/invalid session or wrong credentials
  | "forbidden" // 403
  | "not_found" // 404 (also: another user's resource)
  | "conflict" // 409
  | "validation" // 400 / 422
  | "rate_limited" // 429
  | "server" // 5xx
  | "unknown";

export class ApiError extends Error {
  /** HTTP status, or 0 when no response was received. */
  readonly status: number;
  readonly kind: ApiErrorKind;
  /** Seconds to wait before retrying (from Retry-After on 429), if the server said. */
  readonly retryAfter: number | null;

  constructor(message: string, status: number, kind: ApiErrorKind, retryAfter: number | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.kind = kind;
    this.retryAfter = retryAfter;
  }
}

// Validation messages name the field the way the screens label it.
const FIELD_LABELS: Record<string, string> = {
  email: "Email",
  password: "Password",
  new_password: "New password",
  first_name: "First name",
  last_name: "Last name",
  username: "Username",
  code: "Code",
  name: "Name",
  description: "Description",
  status: "Status",
};

export function kindForStatus(status: number): ApiErrorKind {
  if (status === 401) return "unauthorized";
  if (status === 403) return "forbidden";
  if (status === 404) return "not_found";
  if (status === 409) return "conflict";
  if (status === 400 || status === 422) return "validation";
  if (status === 429) return "rate_limited";
  if (status >= 500) return "server";
  return "unknown";
}

export function parseRetryAfter(value: string | null): number | null {
  if (!value) return null;
  const seconds = Number(value);
  return Number.isFinite(seconds) && seconds >= 0 ? Math.ceil(seconds) : null;
}

/**
 * A safe, readable message for a failed response. Server errors never pass their text through (the backend
 * already answers 500s generically, but a proxy might not); 4xx details are the backend's user-facing messages.
 */
export function messageFor(status: number, body: ApiErrorBody | null, retryAfter: number | null): string {
  const kind = kindForStatus(status);
  if (kind === "server") return "The server hit an unexpected error. Please try again.";
  const detail = body?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const [first] = detail;
    const message = first.msg.replace(/^Value error, /, "");
    const label = FIELD_LABELS[String(first.loc.at(-1))];
    return label ? `${label}: ${message}` : message;
  }
  if (kind === "rate_limited") {
    return retryAfter ? `Too many attempts. Please try again in ${retryAfter} seconds.` : "Too many attempts. Please try again shortly.";
  }
  if (kind === "unauthorized") return "Please sign in again.";
  if (kind === "forbidden") return "You don't have permission to do that.";
  if (kind === "not_found") return "Not found.";
  return `Request failed (HTTP ${status})`;
}

export function networkError(baseUrl: string, _timedOut: boolean): ApiError {
  // The web's wording for both an unreachable backend and a timeout.
  return new ApiError(`Unable to reach the backend at ${baseUrl}`, 0, "network");
}

/** Text for any thrown value, for error boxes. */
export function errorText(err: unknown): string {
  return err instanceof Error ? err.message : "Something went wrong.";
}
