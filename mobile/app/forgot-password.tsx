import { Link, Redirect, router } from "expo-router";
import { useState } from "react";
import { Text, View } from "react-native";

import AuthLayout from "../components/auth/AuthLayout";
import ResendLink from "../components/auth/ResendLink";
import { Button, ErrorBox, FormField, Notice, styles } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useCountdown } from "../hooks/useCountdown";
import { authApi } from "../services/auth";
import { CODE_PATTERN, EMAIL_PATTERN, passwordProblem } from "../utils/authForm";
import { errorText } from "../utils/errors";

type Step = 1 | 2 | 3;
const SUBTITLES: Record<Step, string> = {
  1: "Step 1 of 3 · Find your account",
  2: "Step 2 of 3 · Verify it's you",
  3: "Step 3 of 3 · Choose a new password",
};
const ERROR_TITLES: Record<Step, string> = { 1: "Could not send the code", 2: "Verification failed", 3: "Could not reset password" };

/** The web's ForgotPasswordPage. Three steps: email (must have an account) -> emailed 6-digit code -> new password.
 * Success returns to sign-in. */
export default function ForgotPasswordScreen() {
  const { state } = useAuth();
  const [step, setStep] = useState<Step>(1);
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const resend = useCountdown();

  if (state.status === "authenticated") return <Redirect href="/home" />;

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

  function submitEmail() {
    if (busy || !email.trim()) return;
    if (!EMAIL_PATTERN.test(email.trim())) return setError("Enter a valid email address.");
    void sendCode();
  }

  function verify() {
    if (busy) return;
    if (!CODE_PATTERN.test(code)) return setError("Enter the 6-digit code from the email.");
    void run(async () => {
      const verified = await authApi.verifyResetCode(email.trim(), code);
      setResetToken(verified.verification_token);
      setStep(3);
    });
  }

  function reset() {
    if (busy || !password || !confirm) return;
    const problem = passwordProblem(password, confirm);
    if (problem) return setError(problem);
    void run(async () => {
      await authApi.resetPassword({ email: email.trim(), reset_token: resetToken, new_password: password });
      router.replace({ pathname: "/login", params: { reset: "1", identifier: email.trim() } });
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

  const back = <Button label="Back" variant="secondary" onPress={startOver} disabled={busy} />;

  return (
    <AuthLayout
      title="Reset password"
      subtitle={SUBTITLES[step]}
      footer={
        <>
          Remembered it?{" "}
          <Link href="/login" style={styles.link} accessibilityRole="link">
            Sign in
          </Link>
        </>
      }
    >
      {error && <ErrorBox title={ERROR_TITLES[step]} message={error} />}

      {step === 1 && (
        <>
          <FormField
            label="Email"
            hint="We'll send a 6-digit reset code to this email."
            value={email}
            onChangeText={setEmail}
            autoCapitalize="none"
            autoCorrect={false}
            autoComplete="email"
            textContentType="emailAddress"
            keyboardType="email-address"
            returnKeyType="send"
            onSubmitEditing={submitEmail}
          />
          <Button label={busy ? "Sending code..." : "Send reset code"} onPress={submitEmail} loading={busy} disabled={!email.trim()} />
        </>
      )}

      {step === 2 && (
        <>
          {!error && (
            <Notice tone="info" title="Check your inbox">
              <Text style={styles.noticeMessage}>
                We sent a 6-digit code to <Text style={{ color: "#e4e4e7" }}>{email.trim()}</Text>. It expires in 10 minutes.
              </Text>
            </Notice>
          )}
          <FormField
            label="Reset code"
            value={code}
            onChangeText={(value) => setCode(value.replace(/\D/g, ""))}
            keyboardType="number-pad"
            autoComplete="one-time-code"
            textContentType="oneTimeCode"
            placeholder="000000"
            maxLength={6}
            onSubmitEditing={verify}
          />
          <View style={{ flexDirection: "row", gap: 8 }}>
            {back}
            <View style={{ flex: 1 }}>
              <Button label={busy ? "Verifying..." : "Verify code"} onPress={verify} loading={busy} disabled={code.length !== 6} />
            </View>
          </View>
          <ResendLink seconds={resend.seconds} disabled={busy} onResend={() => void sendCode()} />
        </>
      )}

      {step === 3 && (
        <>
          {!error && <Notice tone="success" title="Code verified" />}
          <FormField
            label="New password"
            hint="At least 8 characters, including a letter and a digit."
            value={password}
            onChangeText={setPassword}
            secureTextEntry
            autoComplete="new-password"
            textContentType="newPassword"
            maxLength={128}
          />
          <FormField
            label="Confirm new password"
            value={confirm}
            onChangeText={setConfirm}
            secureTextEntry
            autoComplete="new-password"
            textContentType="newPassword"
            maxLength={128}
            onSubmitEditing={reset}
          />
          <View style={{ flexDirection: "row", gap: 8 }}>
            {back}
            <View style={{ flex: 1 }}>
              <Button label={busy ? "Resetting..." : "Reset password"} onPress={reset} loading={busy} disabled={!password || !confirm} />
            </View>
          </View>
        </>
      )}
    </AuthLayout>
  );
}
