import { ArrowLeft, ArrowRight, MailCheck, UserPlus } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link } from "react-router";

import ResendLink from "../components/ResendLink";
import UsernameStatus from "../components/UsernameStatus";
import Button from "../components/ui/Button";
import ErrorState from "../components/ui/ErrorState";
import { TextField } from "../components/ui/Field";
import Notice from "../components/ui/Notice";
import { useAuth } from "../hooks/useAuth";
import { useCountdown } from "../hooks/useCountdown";
import { useUsernameCheck } from "../hooks/useUsernameCheck";
import AuthLayout from "../layouts/AuthLayout";
import { authApi } from "../services/auth";
import { CODE_PATTERN, EMAIL_PATTERN, passwordProblem, USERNAME_PATTERN } from "../utils/authForm";
import { cn } from "../utils/cn";
import { errorText } from "../utils/format";

type Step = 1 | 2 | 3;
const SUBTITLES: Record<Step, string> = {
  1: "Step 1 of 3 · Your details",
  2: "Step 2 of 3 · Verify your email",
  3: "Step 3 of 3 · Account credentials",
};

export default function RegisterPage() {
  const { register } = useAuth();
  const [step, setStep] = useState<Step>(1);
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [verificationToken, setVerificationToken] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const resend = useCountdown();
  const usernameCheck = useUsernameCheck(step === 3 ? username : "");

  function go(next: Step) {
    setError(null);
    setStep(next);
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const sendCode = () =>
    run(async () => {
      const sent = await authApi.sendSignupCode(email.trim(), firstName.trim());
      resend.start(sent.resend_after);
      setCode("");
      setStep(2);
    });

  function handleDetails(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!EMAIL_PATTERN.test(email.trim())) return setError("Enter a valid email address.");
    void sendCode();
  }

  function handleVerify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!CODE_PATTERN.test(code.trim())) return setError("Enter the 6-digit code from the email.");
    void run(async () => {
      const verified = await authApi.verifySignupCode(email.trim(), code.trim());
      setVerificationToken(verified.verification_token);
      setStep(3);
    });
  }

  function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const problem = USERNAME_PATTERN.test(username.trim())
      ? passwordProblem(password, confirm)
      : "Username must be 3-30 characters: letters, digits, '.', '_' or '-'.";
    if (problem) return setError(problem);
    void run(async () => {
      try {
        await register({
          first_name: firstName.trim(),
          last_name: lastName.trim(),
          email: email.trim(),
          username: username.trim(),
          password,
          verification_token: verificationToken,
        });
      } catch (err) {
        // The verification expired (30 min) or the email was taken meanwhile: back to where it can be fixed.
        const message = errorText(err);
        if (/verify your email/i.test(message)) setStep(2);
        else if (/email/i.test(message)) setStep(1);
        throw err;
      }
    });
  }

  return (
    <AuthLayout
      title="Create account"
      subtitle={SUBTITLES[step]}
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-zinc-100 underline-offset-4 hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      <div className="grid grid-cols-3 gap-2" aria-hidden>
        {[1, 2, 3].map((n) => (
          <span key={n} className={cn("h-1 rounded-full", n <= step ? "bg-zinc-200" : "bg-surface-strong")} />
        ))}
      </div>

      {step === 1 && (
        <form className="space-y-4" onSubmit={handleDetails} noValidate>
          {error && <ErrorState title="Check your details" message={error} />}
          <div className="grid grid-cols-2 gap-3">
            <TextField
              label="First name"
              autoComplete="given-name"
              required
              maxLength={60}
              autoFocus
              value={firstName}
              onChange={(event) => setFirstName(event.target.value)}
            />
            <TextField
              label="Last name"
              autoComplete="family-name"
              required
              maxLength={60}
              value={lastName}
              onChange={(event) => setLastName(event.target.value)}
            />
          </div>
          <TextField
            label="Email"
            type="email"
            autoComplete="email"
            required
            hint="We'll send a 6-digit code to verify it."
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <Button type="submit" className="w-full" disabled={busy || !firstName.trim() || !lastName.trim() || !email.trim()}>
            {busy ? "Sending code..." : "Continue"}
            <ArrowRight className="size-4" aria-hidden />
          </Button>
        </form>
      )}

      {step === 2 && (
        <form className="space-y-4" onSubmit={handleVerify} noValidate>
          {error ? (
            <ErrorState title="Verification failed" message={error} />
          ) : (
            <Notice tone="info" title="Check your inbox">
              We sent a 6-digit code to <span className="text-zinc-200">{email.trim()}</span>. It expires in 10 minutes.
            </Notice>
          )}
          <TextField
            label="Verification code"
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
            <Button variant="secondary" onClick={() => go(1)} disabled={busy}>
              <ArrowLeft className="size-4" aria-hidden />
              Back
            </Button>
            <Button type="submit" className="flex-1" disabled={busy || code.length !== 6}>
              <MailCheck className="size-4" aria-hidden />
              {busy ? "Verifying..." : "Verify email"}
            </Button>
          </div>
          <ResendLink seconds={resend.seconds} disabled={busy} onResend={() => void sendCode()} />
        </form>
      )}

      {step === 3 && (
        <form className="space-y-4" onSubmit={handleCreate} noValidate>
          {error ? (
            <ErrorState title="Registration failed" message={error} />
          ) : (
            <Notice tone="success" title="Email verified" />
          )}
          <TextField
            label="Username"
            autoComplete="username"
            required
            maxLength={30}
            autoFocus
            hint="3-30 characters: letters, digits, '.', '_' or '-'."
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
          <UsernameStatus status={usernameCheck} />
          <TextField
            label="Password"
            type="password"
            autoComplete="new-password"
            required
            maxLength={128}
            hint="At least 8 characters, including a letter and a digit."
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
          <TextField
            label="Confirm password"
            type="password"
            autoComplete="new-password"
            required
            maxLength={128}
            value={confirm}
            onChange={(event) => setConfirm(event.target.value)}
          />
          <Button
            type="submit"
            className="w-full"
            disabled={busy || !username.trim() || !password || !confirm || usernameCheck === "taken" || usernameCheck === "checking"}
          >
            <UserPlus className="size-4" aria-hidden />
            {busy ? "Creating account..." : "Create account"}
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}
