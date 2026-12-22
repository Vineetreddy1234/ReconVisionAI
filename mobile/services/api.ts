import { API_BASE_URL, API_PREFIX, REQUEST_TIMEOUT_MS } from "../constants/config";
import type { ApiErrorBody, HealthResponse } from "../types/api";
import { ApiError, kindForStatus, messageFor, networkError, parseRetryAfter } from "../utils/errors";
import { session } from "./session";

export { API_PREFIX, ApiError };

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  /** Attach the bearer token. Off for health/login/register. */
  auth?: boolean;
  timeoutMs?: number;
}

/**
 * The one place the mobile app talks to the backend: base URL, bearer token, JSON, timeouts and error
 * normalization (ApiError with a `kind`). A 401 on an authenticated request clears the stored session,
 * which sends the app back to the sign-in screen ("session expired"). It never retries on its own.
 */
async function send(path: string, { method = "GET", body, auth = true, timeoutMs = REQUEST_TIMEOUT_MS }: RequestOptions, accept: string): Promise<Response> {
  if (!API_BASE_URL) {
    throw new ApiError("No backend address is configured for this build (EXPO_PUBLIC_API_BASE_URL).", 0, "config");
  }
  const headers: Record<string, string> = { Accept: accept };
  // Multipart bodies (uploads) go as-is: fetch sets the boundary in Content-Type itself.
  const multipart = body instanceof FormData;
  if (body !== undefined && !multipart) headers["Content-Type"] = "application/json";
  const token = auth ? session.getToken() : null;
  if (token) headers.Authorization = `Bearer ${token}`;

  const controller = new AbortController();
  let timedOut = false;
  const timeout = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : multipart ? body : JSON.stringify(body),
      signal: controller.signal,
    });
  } catch {
    throw networkError(API_BASE_URL, timedOut);
  } finally {
    clearTimeout(timeout);
  }

  if (response.status === 401 && token) await session.clear(); // expired/invalid: back to sign-in

  if (!response.ok) {
    const errorBody = (await response.json().catch(() => null)) as ApiErrorBody | null;
    const retryAfter = parseRetryAfter(response.headers.get("Retry-After"));
    throw new ApiError(messageFor(response.status, errorBody, retryAfter), response.status, kindForStatus(response.status), retryAfter);
  }
  return response;
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await send(path, options, "application/json");
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Protected file bytes (e.g. an investigation image), fetched with the bearer token. */
export async function requestBlob(path: string, options: RequestOptions = {}): Promise<Blob> {
  return (await send(path, options, "*/*")).blob();
}

/**
 * An image source for a protected file that the native image loader fetches itself, with the bearer header
 * (nothing is decoded in JS, and the backend answers `Cache-Control: private, no-store`). Never logged.
 */
export function authorizedSource(path: string): { uri: string; headers: Record<string, string> } | null {
  const token = session.getToken();
  if (!API_BASE_URL || !token) return null;
  return { uri: `${API_BASE_URL}${path}`, headers: { Authorization: `Bearer ${token}` } };
}

export const api = {
  baseUrl: API_BASE_URL,
  getHealth: () => request<HealthResponse>("/health", { auth: false }),
};
