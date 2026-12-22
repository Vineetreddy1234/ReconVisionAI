import { useEffect, useState } from "react";

import { authApi } from "../services/auth";

// The web's rule (frontend/src/utils/authForm.ts); the server re-checks on save.
export const USERNAME_PATTERN = /^[A-Za-z0-9._-]{3,30}$/;

export type UsernameCheck = "idle" | "invalid" | "checking" | "available" | "taken" | "error";

/** The web's useUsernameCheck: whether `username` can be used, asked shortly after typing stops (one request per
 * pause; superseded requests are ignored). Saving re-checks on the server. */
export function useUsernameCheck(username: string): UsernameCheck {
  const value = username.trim().toLowerCase();
  const [result, setResult] = useState<{ value: string; status: UsernameCheck }>({ value: "", status: "idle" });
  const valid = USERNAME_PATTERN.test(value);

  useEffect(() => {
    if (!value || !valid) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      authApi
        .usernameAvailable(value)
        .then((r) => !cancelled && setResult({ value, status: r.available ? "available" : "taken" }))
        .catch(() => !cancelled && setResult({ value, status: "error" }));
    }, 400);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [value, valid]);

  if (!value) return "idle";
  if (!valid) return "invalid";
  return result.value === value ? result.status : "checking";
}
