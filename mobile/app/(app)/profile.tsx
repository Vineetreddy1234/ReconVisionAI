import { KeyRound, LogOut, Mail, Pencil, Trash2, TriangleAlert, UserRound } from "lucide-react-native";
import { type ReactNode, useState } from "react";
import { Alert, Platform, Pressable, Text, View } from "react-native";

import UsernameStatus from "../../components/auth/UsernameStatus";
import { Badge, Button, ErrorBox, FormField, Notice, Screen, styles } from "../../components/ui";
import { useAuth, useCurrentUser } from "../../hooks/useAuth";
import { useCountdown } from "../../hooks/useCountdown";
import { USERNAME_PATTERN, useUsernameCheck } from "../../hooks/useUsernameCheck";
import { authApi } from "../../services/auth";
import { CODE_PATTERN, EMAIL_PATTERN, passwordProblem } from "../../utils/authForm";
import { errorText } from "../../utils/errors";
import { formatDateTime } from "../../utils/format";
import { colors } from "../../utils/theme";

/** The web's ProfilePage: account details, change email, change password, delete account (plus Log out). */
export default function ProfileScreen() {
  const { logout } = useAuth();
  const user = useCurrentUser();
  const name = user.display_name || user.email;

  function confirmLogout() {
    // Signing out only clears this device's session; the token itself stays valid until it expires.
    if (Platform.OS === "web") return logout();
    Alert.alert("Log out?", "You will need to sign in again on this device.", [
      { text: "Cancel", style: "cancel" },
      { text: "Log out", style: "destructive", onPress: logout },
    ]);
  }

  return (
    <Screen>
      <View style={[styles.card, { flexDirection: "row", alignItems: "center", gap: 14 }]}>
        <View
          style={{ width: 56, height: 56, borderRadius: 28, backgroundColor: colors.surfaceStrong, borderWidth: 1, borderColor: colors.border, alignItems: "center", justifyContent: "center" }}
          accessibilityElementsHidden
          importantForAccessibility="no-hide-descendants"
        >
          <Text style={{ color: colors.textSoft, fontSize: 22, fontWeight: "600" }}>{name.charAt(0).toUpperCase()}</Text>
        </View>
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={{ color: colors.title, fontSize: 18, fontWeight: "600" }} numberOfLines={1}>
            {name}
          </Text>
          <Text style={[styles.body, { color: colors.textMuted }]} numberOfLines={1}>
            {user.username ? `@${user.username}` : user.email}
          </Text>
        </View>
      </View>

      <AccountDetails />
      <ChangeEmail />
      <ChangePassword />
      <DeleteAccount />

      <Pressable
        accessibilityRole="button"
        accessibilityLabel="Log out"
        onPress={confirmLogout}
        style={({ pressed }) => [styles.button, styles.buttonSecondary, pressed && styles.buttonPressed]}
      >
        <LogOut color={colors.textSoft} size={18} />
        <Text style={styles.buttonText}>Log out</Text>
      </Pressable>
    </Screen>
  );
}

function Section({ title, icon, action, danger, children }: { title: string; icon: ReactNode; action?: ReactNode; danger?: boolean; children: ReactNode }) {
  return (
    <View style={[styles.card, { gap: 14 }, danger && { borderColor: "rgba(248,113,113,0.2)" }]}>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 8, minHeight: 32 }}>
        {icon}
        <Text style={[styles.cardTitle, { flex: 1 }]} accessibilityRole="header">
          {title}
        </Text>
        {action}
      </View>
      {children}
    </View>
  );
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <View style={{ gap: 4 }}>
      <Text style={styles.muted}>{label}</Text>
      {typeof children === "string" ? (
        <Text style={styles.body} numberOfLines={1}>
          {children}
        </Text>
      ) : (
        children
      )}
    </View>
  );
}

function AccountDetails() {
  const { setUser } = useAuth();
  const user = useCurrentUser();
  const [editing, setEditing] = useState(false);
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [username, setUsername] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);
  // Your own current username is not "taken".
  const unchanged = username.trim().toLowerCase() === (user.username ?? "");
  const usernameCheck = useUsernameCheck(editing && !unchanged ? username : "");

  function startEditing() {
    // Accounts made before names existed have only a display name: start from it ("Daman Singh").
    const [fromDisplayFirst = "", ...fromDisplayRest] = (user.display_name ?? "").trim().split(/\s+/);
    setFirstName(user.first_name ?? fromDisplayFirst);
    setLastName(user.last_name ?? fromDisplayRest.join(" "));
    setUsername(user.username ?? "");
    setError(null);
    setSaved(false);
    setEditing(true);
  }

  async function save() {
    if (!firstName.trim() || !lastName.trim()) return setError("First and last name are required.");
    if (!USERNAME_PATTERN.test(username.trim())) return setError("Username must be 3-30 characters: letters, digits, '.', '_' or '-'.");
    setSaving(true);
    setError(null);
    try {
      setUser(await authApi.updateMe({ first_name: firstName.trim(), last_name: lastName.trim(), username: username.trim() }));
      setEditing(false);
      setSaved(true);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Section
      title="Account details"
      icon={<UserRound color={colors.textMuted} size={16} />}
      action={
        !editing && (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Edit"
            onPress={startEditing}
            style={({ pressed }) => [styles.button, styles.buttonSecondary, { minHeight: 32, paddingHorizontal: 12, gap: 6 }, pressed && styles.buttonPressed]}
          >
            <Pencil color={colors.text} size={14} />
            <Text style={styles.buttonText}>Edit</Text>
          </Pressable>
        )
      }
    >
      {editing ? (
        <>
          {error && <ErrorBox title="Could not save your details" message={error} />}
          <FormField label="First name" autoComplete="given-name" maxLength={60} value={firstName} onChangeText={setFirstName} />
          <FormField label="Last name" autoComplete="family-name" maxLength={60} value={lastName} onChangeText={setLastName} />
          <FormField
            label="Username"
            hint="3-30 characters: letters, digits, '.', '_' or '-'."
            autoCapitalize="none"
            autoCorrect={false}
            maxLength={30}
            value={username}
            onChangeText={setUsername}
          />
          <UsernameStatus status={usernameCheck} />
          <FormField label="Email" value={user.email} editable={false} hint="Use Change email below to update it." />
          <View style={{ flexDirection: "row", gap: 8 }}>
            <Button label="Cancel" variant="secondary" onPress={() => setEditing(false)} disabled={saving} />
            <View style={{ flex: 1 }}>
              <Button
                label={saving ? "Saving..." : "Save changes"}
                onPress={() => void save()}
                loading={saving}
                disabled={usernameCheck === "taken" || usernameCheck === "checking"}
              />
            </View>
          </View>
        </>
      ) : (
        <>
          {saved && <Notice tone="success" title="Your details have been updated." />}
          <Detail label="First name">{user.first_name ?? "—"}</Detail>
          <Detail label="Last name">{user.last_name ?? "—"}</Detail>
          <Detail label="Username">{user.username ? `@${user.username}` : "—"}</Detail>
          <Detail label="Email">{user.email}</Detail>
          <Detail label="Member since">{formatDateTime(user.created_at)}</Detail>
          <Detail label="Status">
            <Badge label={user.is_active ? "Active" : "Disabled"} tone={user.is_active ? "success" : "neutral"} />
          </Detail>
        </>
      )}
    </Section>
  );
}

function ChangeEmail() {
  const { setUser } = useAuth();
  const user = useCurrentUser();
  const [step, setStep] = useState<1 | 2>(1);
  const [newEmail, setNewEmail] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const resend = useCountdown();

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
      const sent = await authApi.sendEmailChangeCode(newEmail.trim());
      resend.start(sent.resend_after);
      setCode("");
      setStep(2);
    });

  function handleSend() {
    if (!EMAIL_PATTERN.test(newEmail.trim())) return setError("Enter a valid email address.");
    setDone(false);
    void sendCode();
  }

  function handleConfirm() {
    if (!CODE_PATTERN.test(code)) return setError("Enter the 6-digit code from the email.");
    void run(async () => {
      setUser(await authApi.confirmEmailChange(newEmail.trim(), code));
      setStep(1);
      setNewEmail("");
      setDone(true);
    });
  }

  return (
    <Section title="Change email" icon={<Mail color={colors.textMuted} size={16} />}>
      {step === 1 ? (
        <>
          {error && <ErrorBox title="Could not send the code" message={error} />}
          {done && !error && <Notice tone="success" title={`Your email is now ${user.email}.`} />}
          <Text style={[styles.body, { color: colors.textMuted }]}>
            Currently <Text style={{ color: colors.text }}>{user.email}</Text>. We&apos;ll send a 6-digit code to the new address; your
            email only changes once you enter it.
          </Text>
          <FormField
            label="New email"
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            value={newEmail}
            onChangeText={setNewEmail}
            onSubmitEditing={handleSend}
          />
          <Button label={busy ? "Sending code..." : "Send code"} onPress={handleSend} loading={busy} disabled={!newEmail.trim()} />
        </>
      ) : (
        <>
          {error ? (
            <ErrorBox title="Could not change your email" message={error} />
          ) : (
            <Notice tone="info" title="Check the new inbox" message={`We sent a 6-digit code to ${newEmail.trim()}. It expires in 10 minutes.`} />
          )}
          <FormField
            label="Confirmation code"
            keyboardType="number-pad"
            autoComplete="one-time-code"
            textContentType="oneTimeCode"
            placeholder="000000"
            maxLength={6}
            value={code}
            onChangeText={(value) => setCode(value.replace(/\D/g, ""))}
            onSubmitEditing={handleConfirm}
          />
          <View style={{ flexDirection: "row", gap: 8 }}>
            <Button
              label="Cancel"
              variant="secondary"
              onPress={() => {
                setError(null);
                setStep(1);
              }}
              disabled={busy}
            />
            <View style={{ flex: 1 }}>
              <Button label={busy ? "Confirming..." : "Confirm new email"} onPress={handleConfirm} loading={busy} disabled={code.length !== 6} />
            </View>
          </View>
          <Text style={[styles.muted, { textAlign: "center" }]}>
            Didn&apos;t get it?{" "}
            {resend.seconds > 0 ? (
              `Resend in ${resend.seconds}s`
            ) : (
              <Text style={{ color: "#e4e4e7", fontWeight: "500" }} accessibilityRole="button" onPress={busy ? undefined : () => void sendCode()}>
                Resend code
              </Text>
            )}
          </Text>
        </>
      )}
    </Section>
  );
}

function ChangePassword() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [saving, setSaving] = useState(false);

  async function submit() {
    const problem = passwordProblem(next, confirm);
    if (problem) return setError(problem);
    setSaving(true);
    setError(null);
    setDone(false);
    try {
      await authApi.changePassword(current, next);
      setCurrent("");
      setNext("");
      setConfirm("");
      setDone(true);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Section title="Change password" icon={<KeyRound color={colors.textMuted} size={16} />}>
      {error && <ErrorBox title="Could not change your password" message={error} />}
      {done && !error && <Notice tone="success" title="Your password has been changed." />}
      <FormField label="Current password" secureTextEntry autoComplete="off" maxLength={128} value={current} onChangeText={setCurrent} />
      <FormField label="New password" secureTextEntry autoComplete="new-password" textContentType="newPassword" maxLength={128} value={next} onChangeText={setNext} />
      <FormField
        label="Confirm new password"
        secureTextEntry
        autoComplete="new-password"
        textContentType="newPassword"
        maxLength={128}
        hint="At least 8 characters, including a letter and a digit."
        value={confirm}
        onChangeText={setConfirm}
      />
      <Button label={saving ? "Changing..." : "Change password"} onPress={() => void submit()} loading={saving} disabled={!current || !next || !confirm} />
    </Section>
  );
}

function DeleteAccount() {
  const { logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  async function remove() {
    setDeleting(true);
    setError(null);
    try {
      await authApi.deleteMe(password);
      logout(); // the account is gone: back to sign-in
    } catch (err) {
      setError(errorText(err));
      setDeleting(false);
    }
  }

  return (
    <Section title="Delete account" icon={<Trash2 color={colors.danger} size={16} />} danger>
      {!open ? (
        <>
          <Text style={[styles.body, { color: colors.textMuted }]}>Permanently delete your account and everything in it. This cannot be undone.</Text>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Delete account"
            onPress={() => setOpen(true)}
            style={({ pressed }) => [styles.button, styles.buttonSecondary, pressed && styles.buttonPressed]}
          >
            <Trash2 color={colors.danger} size={16} />
            <Text style={[styles.buttonText, { color: colors.danger }]}>Delete account</Text>
          </Pressable>
        </>
      ) : (
        <>
          <View
            style={{ flexDirection: "row", gap: 12, borderWidth: 1, borderColor: "rgba(248,113,113,0.2)", backgroundColor: "rgba(248,113,113,0.05)", borderRadius: 8, padding: 14 }}
            accessibilityRole="alert"
          >
            <TriangleAlert color={colors.danger} size={16} />
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={{ color: "#fecaca", fontSize: 14, fontWeight: "500" }}>This permanently deletes your account.</Text>
              <Text style={styles.noticeMessage}>
                All of your investigations, usernames, OSINT results, uploaded images and face data are deleted with it. This cannot be undone.
              </Text>
            </View>
          </View>
          {error && <ErrorBox title="Could not delete your account" message={error} />}
          <FormField label="Enter your password to confirm" secureTextEntry autoComplete="off" maxLength={128} value={password} onChangeText={setPassword} />
          <View style={{ flexDirection: "row", gap: 8 }}>
            <Button
              label="Cancel"
              variant="secondary"
              onPress={() => {
                setOpen(false);
                setPassword("");
                setError(null);
              }}
              disabled={deleting}
            />
            <View style={{ flex: 1 }}>
              <Button label={deleting ? "Deleting..." : "Delete my account"} variant="danger" onPress={() => void remove()} loading={deleting} disabled={!password} />
            </View>
          </View>
        </>
      )}
    </Section>
  );
}
