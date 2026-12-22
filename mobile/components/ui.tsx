import { CircleCheck, Eye, EyeOff, Info, TriangleAlert } from "lucide-react-native";
import { type ReactNode, type Ref, useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  type TextInputProps,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import type { InvestigationStatus } from "../types/investigation";
import { titleCase } from "../utils/format";
import { colors, fonts } from "../utils/theme";

// The primitives mirror frontend/src/components/ui (Card, Notice, ErrorState, Badge, Button, Field, ConfirmDialog):
// same colours, borders, radii, type sizes and wording. Touch targets stay at least 44pt (the web's are 36-40px).

interface ScreenProps {
  children: ReactNode;
  edges?: ("top" | "bottom")[];
  /** Vertically centre the content when it fits (sign-in, sign-up); it still scrolls when it doesn't. */
  centered?: boolean;
  /** Pull-to-refresh: shown while `refreshing`; `onRefresh` should not start a second request (useApiResource joins it). */
  refreshing?: boolean;
  onRefresh?: () => void;
}

/** A scrollable, keyboard-aware screen: the focused field and the submit button stay above the keyboard. */
export function Screen({ children, edges = ["bottom"], centered = false, refreshing = false, onRefresh }: ScreenProps) {
  return (
    <SafeAreaView style={styles.screen} edges={edges}>
      <KeyboardAvoidingView style={styles.screen} behavior={Platform.OS === "ios" ? "padding" : "height"}>
        <ScrollView
          contentContainerStyle={[styles.screenContent, centered && { flexGrow: 1, justifyContent: "center" }]}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="interactive"
          refreshControl={onRefresh ? <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.textMuted} /> : undefined}
        >
          {children}
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

type NoticeTone = "info" | "success" | "warning";
// The web's Notice tones (border /15, background /5, icon, title colour).
const noticeTones: Record<NoticeTone, { border: string; background: string; title: string; icon: string; Icon: typeof Info }> = {
  info: { border: colors.border, background: colors.surface, title: "#e4e4e7", icon: colors.textMuted, Icon: Info },
  success: { border: "rgba(52,211,153,0.15)", background: "rgba(52,211,153,0.05)", title: "#a7f3d0", icon: colors.success, Icon: CircleCheck },
  warning: { border: "rgba(251,191,36,0.15)", background: "rgba(251,191,36,0.05)", title: "#fde68a", icon: colors.warning, Icon: TriangleAlert },
};

/** Non-error feedback (session expired, empty results, guidance). Errors use ErrorBox. */
export function Notice({ tone = "info", title, message, children }: { tone?: NoticeTone; title: string; message?: string | null; children?: ReactNode }) {
  const palette = noticeTones[tone];
  return (
    <View style={[styles.notice, { borderColor: palette.border, backgroundColor: palette.background }]} accessibilityRole="summary">
      <palette.Icon color={palette.icon} size={16} />
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={[styles.noticeTitle, { color: palette.title }]}>{title}</Text>
        {message ? <Text style={styles.noticeMessage}>{message}</Text> : null}
        {children}
      </View>
    </View>
  );
}

/** The web's LoadingState: a spinner and the message, on one line. */
export function LoadingState({ label }: { label: string }) {
  return (
    <View style={styles.loading} accessibilityRole="progressbar" accessibilityLabel={label}>
      <ActivityIndicator size="small" color={colors.textMuted} />
      <Text style={[styles.body, { color: colors.textMuted }]}>{label}</Text>
    </View>
  );
}

export function EmptyState({ icon, title, message, children }: { icon?: ReactNode; title: string; message?: string; children?: ReactNode }) {
  return (
    <View style={[styles.card, styles.emptyState]}>
      {icon}
      <Text style={[styles.body, { color: colors.textSoft, textAlign: "center" }]}>{title}</Text>
      {message ? <Text style={[styles.muted, { textAlign: "center" }]}>{message}</Text> : null}
      {children}
    </View>
  );
}

interface ButtonProps {
  label: string;
  onPress: () => void;
  variant?: "primary" | "secondary" | "danger";
  disabled?: boolean;
  /** Shows a spinner next to the label (pass the web's busy wording as the label, e.g. "Creating..."). */
  loading?: boolean;
}

export function Button({ label, onPress, variant = "primary", disabled, loading }: ButtonProps) {
  const textColor = variant === "primary" ? colors.zinc950 : variant === "danger" ? "#ffffff" : colors.text;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: disabled || loading, busy: loading }}
      disabled={disabled || loading}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        variant === "primary" ? styles.buttonPrimary : variant === "danger" ? styles.buttonDanger : styles.buttonSecondary,
        (disabled || loading) && styles.buttonDisabled,
        pressed && styles.buttonPressed,
      ]}
    >
      {loading ? <ActivityIndicator size="small" color={textColor} /> : null}
      <Text style={[styles.buttonText, { color: textColor }]}>{label}</Text>
    </Pressable>
  );
}

/** The web's TextField: label, input, hint; a password field gets the show/hide eye button. */
export function FormField({ label, hint, ref, ...props }: { label: string; hint?: string; ref?: Ref<TextInput> } & TextInputProps) {
  const [visible, setVisible] = useState(false);
  const password = props.secureTextEntry === true;
  return (
    <View style={styles.field}>
      <Text style={styles.fieldLabel}>{label}</Text>
      <View>
        <TextInput
          ref={ref}
          accessibilityLabel={label}
          accessibilityHint={hint}
          placeholderTextColor={colors.textFaint}
          {...props}
          secureTextEntry={password && !visible}
          style={[styles.input, props.multiline && styles.inputMultiline, password && { paddingRight: 44 }]}
        />
        {password ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={visible ? "Hide password" : "Show password"}
            onPress={() => setVisible((value) => !value)}
            disabled={props.editable === false}
            style={styles.eye}
          >
            {visible ? <EyeOff color={colors.textFaint} size={16} /> : <Eye color={colors.textFaint} size={16} />}
          </Pressable>
        ) : null}
      </View>
      {hint ? <Text style={styles.fieldHint}>{hint}</Text> : null}
    </View>
  );
}

/** The web's ErrorState. */
export function ErrorBox({ title, message }: { title: string; message?: string | null }) {
  return (
    <View style={styles.errorBox} accessibilityRole="alert">
      <TriangleAlert color={colors.danger} size={16} />
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={styles.errorTitle}>{title}</Text>
        {message ? <Text style={styles.errorMessage}>{message}</Text> : null}
      </View>
    </View>
  );
}

export type BadgeTone = "neutral" | "info" | "success" | "warning" | "danger";
// The web's Badge tones (frontend/src/components/ui/Badge.tsx): tinted background, soft border, light text.
const badgeTones: Record<BadgeTone, { border: string; background: string; text: string }> = {
  neutral: { border: "rgba(82,82,91,0.5)", background: "rgba(63,63,70,0.4)", text: colors.textSoft },
  info: { border: "rgba(56,189,248,0.25)", background: "rgba(56,189,248,0.1)", text: colors.info },
  success: { border: "rgba(16,185,129,0.3)", background: "rgba(5,150,105,0.2)", text: colors.success },
  warning: { border: "rgba(251,191,36,0.2)", background: "rgba(251,191,36,0.1)", text: colors.warning },
  danger: { border: "rgba(248,113,113,0.2)", background: "rgba(248,113,113,0.1)", text: colors.danger },
};

/** A small label (the web's Badge): platform, match type, status. */
export function Badge({ label, tone = "neutral", accessibilityLabel }: { label: string; tone?: BadgeTone; accessibilityLabel?: string }) {
  const palette = badgeTones[tone];
  return (
    <View style={[styles.badge, { borderColor: palette.border, backgroundColor: palette.background }]} accessibilityLabel={accessibilityLabel}>
      <Text style={[styles.badgeLabel, { color: palette.text }]}>{label}</Text>
    </View>
  );
}

// The web's InvestigationStatusBadge tones.
const statusTones: Record<InvestigationStatus, BadgeTone> = { DRAFT: "neutral", ACTIVE: "success", COMPLETED: "info", ARCHIVED: "neutral" };

export function StatusBadge({ status }: { status: InvestigationStatus }) {
  return <Badge label={titleCase(status)} tone={statusTones[status] ?? "neutral"} accessibilityLabel={`Status: ${titleCase(status)}`} />;
}

/** A bottom sheet over the screen (actions, confirmations). The backdrop and Android Back close it unless `busy`. */
export function Sheet({ visible, title, onClose, busy, children }: { visible: boolean; title: string; onClose: () => void; busy?: boolean; children: ReactNode }) {
  const close = () => {
    if (!busy) onClose();
  };
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={close}>
      <View style={styles.sheetBackdrop}>
        <Pressable style={StyleSheet.absoluteFill} onPress={close} accessibilityLabel="Close" />
        <SafeAreaView edges={["bottom"]} style={styles.sheet} accessibilityViewIsModal>
          <Text style={styles.sheetTitle} accessibilityRole="header">
            {title}
          </Text>
          {children}
        </SafeAreaView>
      </View>
    </Modal>
  );
}

interface ConfirmSheetProps {
  visible: boolean;
  title: string;
  message: ReactNode;
  confirmLabel: string;
  /** The web's busy wording on the confirm button ("Deleting...", "Removing..."). */
  busyLabel?: string;
  busy?: boolean;
  error?: string | null;
  onConfirm: () => void;
  onCancel: () => void;
}

/** "Are you sure?" for destructive actions (the web's ConfirmDialog). The error stays inside, next to the retry. */
export function ConfirmSheet({ visible, title, message, confirmLabel, busyLabel = "Deleting...", busy, error, onConfirm, onCancel }: ConfirmSheetProps) {
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={() => !busy && onCancel()}>
      <View style={styles.sheetBackdrop}>
        <Pressable style={StyleSheet.absoluteFill} onPress={() => !busy && onCancel()} accessibilityLabel="Close" />
        <SafeAreaView edges={["bottom"]} style={styles.sheet} accessibilityViewIsModal>
          <View style={{ flexDirection: "row", gap: 12, alignItems: "flex-start" }}>
            <View style={styles.dangerIcon}>
              <TriangleAlert color={colors.danger} size={16} />
            </View>
            <View style={{ flex: 1, gap: 6, paddingTop: 4 }}>
              <Text style={styles.sheetTitle} accessibilityRole="header">
                {title}
              </Text>
              <Text style={[styles.body, { color: colors.textMuted }]}>{message}</Text>
            </View>
          </View>
          {error ? (
            <Text style={styles.dialogError} accessibilityRole="alert">
              {error}
            </Text>
          ) : null}
          <Button label={busy ? busyLabel : confirmLabel} variant="danger" onPress={onConfirm} disabled={busy} />
          <Button label="Cancel" variant="secondary" onPress={onCancel} disabled={busy} />
        </SafeAreaView>
      </View>
    </Modal>
  );
}

export const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  screenContent: { padding: 16, gap: 16 },
  card: {
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    borderRadius: 12, // rounded-xl
    padding: 20, // p-5
    gap: 8,
  },
  title: { color: colors.title, fontSize: 24, fontWeight: "600", letterSpacing: -0.4 }, // text-2xl semibold tracking-tight
  subtitle: { color: colors.textMuted, fontSize: 14 },
  heading: { color: colors.textMuted, fontSize: 12, fontWeight: "600", letterSpacing: 0.8 },
  cardTitle: { color: colors.text, fontSize: 14, fontWeight: "600" }, // the web's Card title
  body: { color: colors.text, fontSize: 14 }, // text-sm
  muted: { color: colors.textFaint, fontSize: 12 }, // text-xs zinc-500
  button: { flexDirection: "row", gap: 8, borderRadius: 8, paddingHorizontal: 14, alignItems: "center", minHeight: 44, justifyContent: "center" },
  buttonPrimary: { backgroundColor: "#e4e4e7" }, // the web's zinc-50 -> zinc-300 "brushed silver" gradient, as a solid
  buttonSecondary: { borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surfaceStrong },
  buttonDanger: { backgroundColor: colors.destructive },
  buttonDisabled: { opacity: 0.5 },
  buttonPressed: { opacity: 0.85 },
  buttonText: { color: colors.text, fontSize: 14, fontWeight: "500" },
  buttonTextPrimary: { color: colors.zinc950 },
  field: { gap: 6 },
  fieldLabel: { color: colors.textSoft, fontSize: 12, fontWeight: "500" },
  fieldHint: { color: colors.textFaint, fontSize: 12 },
  link: { color: colors.text, fontWeight: "500" }, // the web: zinc-100 medium, underline only on hover
  input: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
    minHeight: 44,
    color: colors.text,
    fontSize: 14,
    backgroundColor: colors.panel,
  },
  inputMultiline: { minHeight: 96, textAlignVertical: "top" },
  eye: { position: "absolute", right: 0, top: 0, bottom: 0, width: 44, alignItems: "center", justifyContent: "center" },
  errorBox: {
    flexDirection: "row",
    gap: 12,
    borderWidth: 1,
    borderColor: "rgba(248,113,113,0.15)",
    backgroundColor: "rgba(248,113,113,0.05)",
    borderRadius: 8,
    padding: 14,
  },
  errorTitle: { color: "#fecaca", fontSize: 14, fontWeight: "500" },
  errorMessage: { color: colors.textMuted, fontSize: 12, fontFamily: fonts.mono },
  badge: { alignSelf: "flex-start", borderWidth: 1, borderRadius: 6, paddingHorizontal: 8, paddingVertical: 2 },
  badgeLabel: { fontSize: 12, fontWeight: "500" },
  notice: { flexDirection: "row", gap: 12, borderWidth: 1, borderRadius: 8, padding: 14 },
  noticeTitle: { fontSize: 14, fontWeight: "500" },
  noticeMessage: { color: colors.textMuted, fontSize: 12 },
  loading: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 8 },
  emptyState: { alignItems: "center", paddingVertical: 40, gap: 6 },
  sheetBackdrop: { flex: 1, justifyContent: "flex-end", backgroundColor: "rgba(0,0,0,0.7)" },
  sheet: {
    backgroundColor: colors.surface,
    borderTopLeftRadius: 12,
    borderTopRightRadius: 12,
    borderWidth: 1,
    borderColor: colors.border,
    padding: 20,
    gap: 16,
  },
  sheetTitle: { color: colors.title, fontSize: 16, fontWeight: "600" },
  dangerIcon: { width: 36, height: 36, borderRadius: 18, backgroundColor: "rgba(239,68,68,0.15)", alignItems: "center", justifyContent: "center" },
  dialogError: {
    borderWidth: 1,
    borderColor: "rgba(248,113,113,0.2)",
    backgroundColor: "rgba(248,113,113,0.1)",
    borderRadius: 6,
    paddingHorizontal: 12,
    paddingVertical: 8,
    color: "#fecaca",
    fontSize: 14,
  },
});
