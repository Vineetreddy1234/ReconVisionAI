import Constants from "expo-constants";

/**
 * Where the FastAPI backend is, as reachable FROM THE DEVICE running the app.
 *
 * 1. `EXPO_PUBLIC_API_BASE_URL` (mobile/.env) always wins. Use it for emulators, devices and release builds.
 * 2. Development only: if it is unset, use the computer that serves this JS bundle (Expo's host address) on
 *    port 8000, so a physical phone on the same network reaches the backend instead of itself ("localhost"
 *    on a phone is the phone).
 * 3. Otherwise (a release build without configuration) there is no URL, and the app shows a configuration error
 *    instead of silently calling the wrong machine.
 */
export const BACKEND_PORT = 8000;

export function resolveApiBaseUrl(configured: string | undefined, hostUri: string | undefined, isDev: boolean): string | null {
  const explicit = configured?.trim();
  if (explicit) return explicit.replace(/\/+$/, "");
  if (isDev && hostUri) {
    const host = hostUri.split(":")[0];
    if (host) return `http://${host}:${BACKEND_PORT}`;
  }
  return null;
}

export const API_BASE_URL = resolveApiBaseUrl(process.env.EXPO_PUBLIC_API_BASE_URL, Constants.expoConfig?.hostUri, __DEV__);
export const API_PREFIX = "/api/v1";
export const REQUEST_TIMEOUT_MS = 15_000;
