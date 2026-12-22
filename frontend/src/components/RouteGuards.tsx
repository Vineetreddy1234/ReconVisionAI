import { Navigate, Outlet, useLocation } from "react-router";

import { useAuth } from "../hooks/useAuth";
import Button from "./ui/Button";
import ErrorState from "./ui/ErrorState";
import LoadingState from "./ui/LoadingState";

function FullPage({ children }: { children: React.ReactNode }) {
  return <div className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4">{children}</div>;
}

/** Renders child routes only for a signed-in user; nothing protected is rendered before that. */
export function ProtectedRoute() {
  const { state, retry } = useAuth();
  const location = useLocation();

  if (state.status === "loading") {
    return (
      <FullPage>
        <LoadingState message="Restoring session..." />
      </FullPage>
    );
  }
  if (state.status === "error") {
    return (
      <FullPage>
        <ErrorState
          title="Backend unavailable"
          message={state.message}
          action={
            <Button variant="secondary" onClick={retry}>
              Retry
            </Button>
          }
        />
      </FullPage>
    );
  }
  if (state.status === "anonymous") return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <Outlet />;
}

/** Login/register: signed-in users are sent on to where they were going. */
export function PublicOnlyRoute() {
  const { state } = useAuth();
  const location = useLocation();
  if (state.status === "authenticated") {
    const from = (location.state as { from?: string } | null)?.from;
    return <Navigate to={from ?? "/dashboard"} replace />;
  }
  return <Outlet />;
}
