import { useEffect, useState } from "react";

import { authApi } from "../services/auth";
import { USERNAME_PATTERN } from "../utils/authForm";

export type UsernameCheck = "idle" | "invalid" | "checking" | "available" | "taken" | "error";

/** Whether `username` can be used, checked against the database shortly after typing stops.
 * `current` (the account's own username) always counts as available. Saving re-checks on the server. */
export function useUsernameCheck(username: string, current?: string | null): UsernameCheck {
  const value = username.trim().toLowerCase();
  const [result, setResult] = useState<{ value: string; status: UsernameCheck }>({ value: "", status: "idle" });

  const ownName = !!current && value === current.toLowerCase();
  const valid = USERNAME_PATTERN.test(value);

  useEffect(() => {
    if (!value || ownName || !valid) return;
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
  }, [value, ownName, valid]);

  if (!value) return "idle";
  if (ownName) return "available";
  if (!valid) return "invalid";
  return result.value === value ? result.status : "checking";
}
