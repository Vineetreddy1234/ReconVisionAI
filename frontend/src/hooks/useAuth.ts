import { useContext } from "react";

import { AuthContext, type AuthContextValue } from "../context/authContext";

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}

/** For screens behind <ProtectedRoute>, where a user is guaranteed. */
export function useCurrentUser() {
  const { state } = useAuth();
  if (state.status !== "authenticated") throw new Error("useCurrentUser requires an authenticated session");
  return state.user;
}
