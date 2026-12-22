import { type FormEvent, useState } from "react";
import { Link, useLocation } from "react-router";

import Button from "../components/ui/Button";
import ErrorState from "../components/ui/ErrorState";
import Notice from "../components/ui/Notice";
import { TextField } from "../components/ui/Field";
import { useAuth } from "../hooks/useAuth";
import AuthLayout from "../layouts/AuthLayout";
import { errorText } from "../utils/format";

export default function LoginPage() {
  const { state, login } = useAuth();
  // Set by the forgot-password page after a successful reset.
  const resetState = useLocation().state as { passwordReset?: boolean; email?: string } | null;
  const [identifier, setIdentifier] = useState(resetState?.email ?? "");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await login({ identifier: identifier.trim(), password });
    } catch (err) {
      setError(errorText(err));
      setSubmitting(false);
    }
  }

  const expired = state.status === "anonymous" && state.reason === "expired";

  return (
    <AuthLayout
      title="Sign in"
      subtitle="Sign in to your investigation workspace"
      footer={
        <>
          Don&apos;t have an account?{" "}
          <Link to="/register" className="font-medium text-zinc-100 underline-offset-4 hover:underline">
            Sign up
          </Link>
        </>
      }
    >
      <form className="space-y-4" onSubmit={handleSubmit} noValidate>
        {expired && !error && <ErrorState title="Your session has expired" message="Please sign in again." />}
        {error && <ErrorState title="Sign-in failed" message={error} />}
        {resetState?.passwordReset && !error && <Notice tone="success" title="Password reset. Sign in with your new password." />}
        <TextField
          label="Email or username"
          type="text"
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          required
          value={identifier}
          onChange={(event) => setIdentifier(event.target.value)}
        />
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <div className="-mt-2 text-right">
          <Link to="/forgot-password" className="text-xs text-zinc-400 underline-offset-4 hover:text-zinc-100 hover:underline">
            Forgot password?
          </Link>
        </div>
        <Button type="submit" className="w-full" disabled={submitting || !identifier.trim() || !password}>
          {submitting ? "Signing in..." : "Sign in"}
        </Button>
      </form>
    </AuthLayout>
  );
}
