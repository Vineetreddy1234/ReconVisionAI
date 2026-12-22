import { Link, Redirect, useLocalSearchParams } from "expo-router";
import { useRef, useState } from "react";
import { type TextInput, View } from "react-native";

import AuthLayout from "../components/auth/AuthLayout";
import { Button, ErrorBox, FormField, Notice, styles } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { errorText } from "../utils/errors";

/** The web's LoginPage: same structure and wording. */
export default function LoginScreen() {
  const { state, login } = useAuth();
  // Set by the forgot-password screen after a successful reset (the web passes the same in its navigation state).
  const { reset, identifier: resetIdentifier } = useLocalSearchParams<{ reset?: string; identifier?: string }>();
  const [identifier, setIdentifier] = useState(resetIdentifier ?? "");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const passwordRef = useRef<TextInput>(null);

  if (state.status === "authenticated") return <Redirect href="/home" />;

  async function handleSubmit() {
    if (submitting || !identifier.trim() || !password) return;
    setSubmitting(true);
    setError(null);
    try {
      await login({ identifier: identifier.trim(), password });
    } catch (err) {
      // The backend's messages are already generic ("Incorrect email, username or password", lockout with a wait time).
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
          <Link href="/register" style={styles.link} accessibilityRole="link">
            Sign up
          </Link>
        </>
      }
    >
      {expired && !error && <ErrorBox title="Your session has expired" message="Please sign in again." />}
      {error && <ErrorBox title="Sign-in failed" message={error} />}
      {reset === "1" && !error && <Notice tone="success" title="Password reset. Sign in with your new password." />}
      <FormField
        label="Email or username"
        value={identifier}
        onChangeText={setIdentifier}
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="username"
        keyboardType="email-address"
        textContentType="username"
        returnKeyType="next"
        onSubmitEditing={() => passwordRef.current?.focus()}
        submitBehavior="submit"
      />
      <FormField
        ref={passwordRef}
        label="Password"
        value={password}
        onChangeText={setPassword}
        secureTextEntry
        autoComplete="current-password"
        textContentType="password"
        returnKeyType="go"
        onSubmitEditing={() => void handleSubmit()}
      />
      <View style={{ alignItems: "flex-end", marginTop: -8 }}>
        <Link href="/forgot-password" style={[styles.muted, { color: "#a1a1aa", paddingVertical: 6 }]} accessibilityRole="link">
          Forgot password?
        </Link>
      </View>
      <Button label={submitting ? "Signing in..." : "Sign in"} onPress={() => void handleSubmit()} loading={submitting} disabled={!identifier.trim() || !password} />
    </AuthLayout>
  );
}
