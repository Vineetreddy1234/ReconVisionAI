import { Link, Redirect } from "expo-router";
import { useState } from "react";
import { View } from "react-native";

import AuthLayout from "../components/auth/AuthLayout";
import ResendLink from "../components/auth/ResendLink";
import UsernameStatus from "../components/auth/UsernameStatus";
import { Button, ErrorBox, FormField, Notice, styles } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useCountdown } from "../hooks/useCountdown";
import { USERNAME_PATTERN, useUsernameCheck } from "../hooks/useUsernameCheck";
import { authApi } from "../services/auth";
import { EMAIL_PATTERN, passwordProblem } from "../utils/authForm";
import { colors } from "../utils/theme";
import { errorText } from "../utils/errors";


type Step = 1 | 2 | 3;
const SUBTITLES: Record<Step, string> = {
  1: "Step 1 of 3 · Your details",
  2: "Step 2 of 3 · Verify your email",
  3: "Step 3 of 3 · Account credentials",
};
const ERROR_TITLES: Record<Step, string> = { 1: "Check your details", 2: "Verification failed", 3: "Registration failed" };

export default function RegisterScreen() {
  const { state, register } = useAuth();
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

  if (state.status === "authenticated") return <Redirect href="/home" />;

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

  function sendCode() {
    if (!EMAIL_PATTERN.test(email.trim())) return setError("Enter a valid email address.");
    void run(async () => {
      const sent = await authApi.sendSignupCode(email.trim(), firstName.trim());
      resend.start(sent.resend_after);
      setCode("");
      setStep(2);
    });
  }

  function verify() {
    if (!/^\d{6}$/.test(code)) return setError("Enter the 6-digit code from the email.");
    void run(async () => {
      const verified = await authApi.verifySignupCode(email.trim(), code);
      setVerificationToken(verified.verification_token);
      setStep(3);
    });
  }

  function create() {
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
        const message = errorText(err);
        if (/verify your email/i.test(message)) setStep(2);
        else if (/email/i.test(message)) setStep(1);
        throw err;
      }
    });
  }

  function back(to: Step) {
    setError(null);
    setStep(to);
  }

  return (
    <AuthLayout
      title="Create account"
      subtitle={SUBTITLES[step]}
      footer={
        <>
          Already have an account?{" "}
          <Link href="/login" style={styles.link} accessibilityRole="link">
            Sign in
          </Link>
        </>
      }
    >
      <View style={{ flexDirection: "row", gap: 8 }} accessibilityLabel={SUBTITLES[step]}>
        {([1, 2, 3] as const).map((n) => (
          <View key={n} style={{ flex: 1, height: 4, borderRadius: 2, backgroundColor: n <= step ? "#e4e4e7" : colors.surfaceStrong }} />
        ))}
      </View>
      {error && <ErrorBox title={ERROR_TITLES[step]} message={error} />}
      {step === 1 && (
        <>
          <FormField label="First name" value={firstName} onChangeText={setFirstName} autoComplete="given-name" textContentType="givenName" maxLength={60} />
          <FormField label="Last name" value={lastName} onChangeText={setLastName} autoComplete="family-name" textContentType="familyName" maxLength={60} />
          <FormField
            label="Email"
            hint="We'll send a 6-digit code to verify it."
            value={email}
            onChangeText={setEmail}
            autoCapitalize="none"
            autoCorrect={false}
            autoComplete="email"
            textContentType="emailAddress"
            keyboardType="email-address"
            onSubmitEditing={sendCode}
          />
          <Button label={busy ? "Sending code..." : "Continue"} onPress={sendCode} loading={busy} disabled={!firstName.trim() || !lastName.trim() || !email.trim()} />
        </>
      )}
      {step === 2 && (
        <>
          {!error && <Notice tone="info" title="Check your inbox" message={`We sent a 6-digit code to ${email.trim()}. It expires in 10 minutes.`} />}
          <FormField
            label="Verification code"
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
            <Button label="Back" variant="secondary" onPress={() => back(1)} disabled={busy} />
            <View style={{ flex: 1 }}>
              <Button label={busy ? "Verifying..." : "Verify email"} onPress={verify} loading={busy} disabled={code.length !== 6} />
            </View>
          </View>
          <ResendLink seconds={resend.seconds} disabled={busy} onResend={sendCode} />
        </>
      )}
      {step === 3 && (
        <>
          {!error && <Notice tone="success" title="Email verified" />}
          <FormField
            label="Username"
            hint="3-30 characters: letters, digits, '.', '_' or '-'."
            value={username}
            onChangeText={setUsername}
            autoCapitalize="none"
            autoCorrect={false}
            autoComplete="username"
            textContentType="username"
            maxLength={30}
          />
          <UsernameStatus status={usernameCheck} />
          <FormField
            label="Password"
            hint="At least 8 characters, including a letter and a digit."
            value={password}
            onChangeText={setPassword}
            secureTextEntry
            autoComplete="new-password"
            textContentType="newPassword"
            maxLength={128}
          />
          <FormField
            label="Confirm password"
            value={confirm}
            onChangeText={setConfirm}
            secureTextEntry
            autoComplete="new-password"
            textContentType="newPassword"
            maxLength={128}
            onSubmitEditing={create}
          />
          <Button
            label={busy ? "Creating account..." : "Create account"}
            onPress={create}
            loading={busy}
            disabled={!username.trim() || !password || !confirm || usernameCheck === "taken" || usernameCheck === "checking"}
          />
        </>
      )}
    </AuthLayout>
  );
}
