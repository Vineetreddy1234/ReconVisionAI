import { createContext } from "react";

import type { User, UserLogin, UserRegister } from "../types/auth";

export type AuthState =
  | { status: "loading" }
  | { status: "anonymous"; reason?: "expired" }
  | { status: "authenticated"; user: User }
  /** Token present but the backend is unreachable: keep the token, offer a retry. */
  | { status: "error"; message: string };

export interface AuthContextValue {
  state: AuthState;
  login: (data: UserLogin) => Promise<void>;
  register: (data: UserRegister) => Promise<void>;
  logout: () => void;
  /** Replace the signed-in user after a profile change (name, username, email). */
  setUser: (user: User) => void;
  retry: () => void;
}

export const AuthContext = createContext<AuthContextValue | null>(null);
