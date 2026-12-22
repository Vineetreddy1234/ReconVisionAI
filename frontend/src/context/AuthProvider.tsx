import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ApiError } from "../services/api";
import { authApi } from "../services/auth";
import { session } from "../services/session";
import type { User, UserLogin, UserRegister } from "../types/auth";
import { AuthContext, type AuthState } from "./authContext";

export default function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>(() =>
    session.getToken() ? { status: "loading" } : { status: "anonymous" },
  );
  const loggingOut = useRef(false);

  const loadUser = useCallback(async () => {
    if (!session.getToken()) {
      setState({ status: "anonymous" });
      return;
    }
    setState({ status: "loading" });
    try {
      setState({ status: "authenticated", user: await authApi.me() });
    } catch (err) {
      if (err instanceof ApiError && err.status === 0) {
        setState({ status: "error", message: err.message });
      } else {
        session.clear(); // invalid, expired or disabled: never stay half-signed-in
        setState({ status: "anonymous" });
      }
    }
  }, []);

  useEffect(() => {
    void loadUser();
  }, [loadUser]);

  // The API client clears the token on any 401; reflect that everywhere at once.
  useEffect(
    () =>
      session.subscribe(() => {
        if (session.getToken()) return;
        const expired = !loggingOut.current;
        loggingOut.current = false;
        setState((previous) =>
          previous.status === "authenticated" && expired
            ? { status: "anonymous", reason: "expired" }
            : { status: "anonymous" },
        );
      }),
    [],
  );

  const login = useCallback(async (data: UserLogin) => {
    const token = await authApi.login(data);
    session.setToken(token.access_token);
    setState({ status: "authenticated", user: await authApi.me() });
  }, []);

  const register = useCallback(
    async (data: UserRegister) => {
      await authApi.register(data);
      await login({ identifier: data.email, password: data.password });
    },
    [login],
  );

  const logout = useCallback(() => {
    loggingOut.current = true;
    session.clear();
  }, []);

  const value = useMemo(
    () => ({
      state,
      login,
      register,
      logout,
      retry: () => void loadUser(),
      setUser: (user: User) => setState({ status: "authenticated", user }),
    }),
    [state, login, register, logout, loadUser],
  );

  return <AuthContext value={value}>{children}</AuthContext>;
}
