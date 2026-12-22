import { ArrowLeft, KeyRound, Send } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router";

import ResendLink from "../components/ResendLink";
import Button from "../components/ui/Button";
import ErrorState from "../components/ui/ErrorState";
import { TextField } from "../components/ui/Field";
import Notice from "../components/ui/Notice";
import { useCountdown } from "../hooks/useCountdown";
import AuthLayout from "../layouts/AuthLayout";
import { authApi } from "../services/auth";
import { CODE_PATTERN, EMAIL_PATTERN, passwordProblem } from "../utils/authForm";
import { errorText } from "../utils/format";

type Step = 1 | 2 | 3;
const SUBTITLES: Record<Step, string> = {
  1: "Step 1 of 3 · Find your account",
  2: "Step 2 of 3 · Verify it's you",
  3: "Step 3 of 3 · Choose a new password",
};
const ERROR_TITLES: Record<Step, string> = { 1: "Could not send the code", 2: "Verification failed", 3: "Could not reset password" };

/** Three steps, like sign-up: email (must have an account) -> emailed 6-digit code -> new password.
 * Success returns to sign-in with a notice. */
export default function ForgotPasswordPage() {
  const navigate = useNavigate();
  const [step, setStep] = useState<Step>(1);
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const resend = useCountdown();

  async function run(action: () => Promise<void>, keepBusy = false) {
    setBusy(true);
    setError(null);
    try {
      await action();
      if (!keepBusy) setBusy(false);
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  const sendCode = () =>
    run(async () => {
      const sent = await authApi.forgotPassword(email.trim());
      resend.start(sent.resend_after);
      setCode("");
      setStep(2);
    });

  function handleEmail(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!EMAIL_PATTERN.test(email.trim())) return setError("Enter a valid email address.");
    void sendCode();
  }

  function handleCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!CODE_PATTERN.test(code)) return setError("Enter the 6-digit code from the email.");
    void run(async () => {
      const verified = await authApi.verifyResetCode(email.trim(), code);
      setResetToken(verified.verification_token);
      setStep(3);
    });
  }

  function handleReset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const problem = passwordProblem(password, confirm);
    if (problem) return setError(problem);
    void run(async () => {
      await authApi.resetPassword({ email: email.trim(), reset_token: resetToken, new_password: password });
      navigate("/login", { replace: true, state: { passwordReset: true, email: email.trim() } });
    }, true);
  }

  function startOver() {
    // The code is used up once verified, so going back from step 3 means asking for a new one.
    setError(null);
    setCode("");
    setResetToken("");
    setPassword("");
    setConfirm("");
    setStep(1);
  }

  return (
    <AuthLayout
      title="Reset password"
      subtitle={SUBTITLES[step]}
      footer={
        <>
          Remembered it?{" "}
          <Link to="/login" className="font-medium text-zinc-100 underline-offset-4 hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      {error && <ErrorState title={ERROR_TITLES[step]} message={error} />}

      {step === 1 && (
        <form className="space-y-4" onSubmit={handleEmail} noValidate>
          <TextField
            label="Email"
            type="email"
            autoComplete="email"
            required
            autoFocus
            hint="We'll send a 6-digit reset code to this email."
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <Button type="submit" className="w-full" disabled={busy || !email.trim()}>
            <Send className="size-4" aria-hidden />
            {busy ? "Sending code..." : "Send reset code"}
          </Button>
        </form>
      )}

      {step === 2 && (
        <form className="space-y-4" onSubmit={handleCode} noValidate>
          {!error && (
            <Notice tone="info" title="Check your inbox">
              We sent a 6-digit code to <span className="text-zinc-200">{email.trim()}</span>. It expires in 10 minutes.
            </Notice>
          )}
          <TextField
            label="Reset code"
            inputMode="numeric"
            autoComplete="one-time-code"
            required
            maxLength={6}
            autoFocus
            placeholder="000000"
            className="text-center font-mono text-lg tracking-[0.5em]"
            value={code}
            onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))}
          />
          <div className="flex gap-2">
            <Button variant="secondary" onClick={startOver} disabled={busy}>
              <ArrowLeft className="size-4" aria-hidden />
              Back
            </Button>
            <Button type="submit" className="flex-1" disabled={busy || code.length !== 6}>
              {busy ? "Verifying..." : "Verify code"}
            </Button>
          </div>
          <ResendLink seconds={resend.seconds} disabled={busy} onResend={() => void sendCode()} />
        </form>
      )}

      {step === 3 && (
        <form className="space-y-4" onSubmit={handleReset} noValidate>
          {!error && <Notice tone="success" title="Code verified" />}
          <TextField
            label="New password"
            type="password"
            autoComplete="new-password"
            required
            maxLength={128}
            autoFocus
            hint="At least 8 characters, including a letter and a digit."
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
          <TextField
            label="Confirm new password"
            type="password"
            autoComplete="new-password"
            required
            maxLength={128}
            value={confirm}
            onChange={(event) => setConfirm(event.target.value)}
          />
          <div className="flex gap-2">
            <Button variant="secondary" onClick={startOver} disabled={busy}>
              <ArrowLeft className="size-4" aria-hidden />
              Back
            </Button>
            <Button type="submit" className="flex-1" disabled={busy || !password || !confirm}>
              <KeyRound className="size-4" aria-hidden />
              {busy ? "Resetting..." : "Reset password"}
            </Button>
          </div>
        </form>
      )}
    </AuthLayout>
  );
}
