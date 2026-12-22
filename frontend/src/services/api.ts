import type { ApiErrorBody, HealthResponse } from "../types/api";
import { session } from "./session";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(/\/+$/, "");
export const API_PREFIX = "/api/v1";
const REQUEST_TIMEOUT_MS = 10000;

export class ApiError extends Error {
  /** HTTP status, or 0 when the backend could not be reached. */
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  /** Attach the bearer token. Off for health/login/register. */
  auth?: boolean;
  /** Override the default timeout (e.g. OSINT discovery, which contacts external sites). */
  timeoutMs?: number;
}

// Field names worth naming in a message; others (e.g. input_value) have self-explanatory messages.
const FIELD_LABELS: Record<string, string> = {
  email: "Email",
  password: "Password",
  new_password: "New password",
  code: "Code",
  username: "Username",
  first_name: "First name",
  last_name: "Last name",
  name: "Name",
  description: "Description",
  status: "Status",
};

/** A message that is safe and useful to show the user. Never includes server internals. */
function errorMessage(body: ApiErrorBody | null, status: number): string {
  if (status >= 500) return "The server hit an unexpected error. Please try again.";
  const detail = body?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const [first] = detail;
    const message = first.msg.replace(/^Value error, /, "");
    const label = FIELD_LABELS[String(first.loc.at(-1))];
    return label ? `${label}: ${message}` : message;
  }
  if (status === 403) return "You don't have permission to do that.";
  if (status === 404) return "Not found.";
  return `Request failed (HTTP ${status})`;
}

/** The one place the web app talks to the backend. Returns the successful Response or throws ApiError. */
async function send(
  path: string,
  { method = "GET", body, auth = true, timeoutMs = REQUEST_TIMEOUT_MS }: RequestOptions,
  accept: string,
): Promise<Response> {
  const headers: Record<string, string> = { Accept: accept };
  const isForm = body instanceof FormData; // the browser sets the multipart boundary itself
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  const token = auth ? session.getToken() : null;
  if (token) headers.Authorization = `Bearer ${token}`;

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch {
    throw new ApiError(`Unable to reach the backend at ${API_BASE_URL}`, 0);
  }

  // Expired/invalid token: drop it so every screen falls back to the login page.
  if (response.status === 401 && token) session.clear();

  if (!response.ok) {
    const errorBody = (await response.json().catch(() => null)) as ApiErrorBody | null;
    throw new ApiError(errorMessage(errorBody, response.status), response.status);
  }
  return response;
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await send(path, options, "application/json");
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Authenticated binary download (e.g. an image file, which a plain <img src> could not authorize). */
export async function requestBlob(path: string, options: RequestOptions = {}): Promise<Blob> {
  return (await send(path, options, "*/*")).blob();
}

export const api = {
  baseUrl: API_BASE_URL,
  getHealth: () => request<HealthResponse>("/health", { auth: false }),
};
