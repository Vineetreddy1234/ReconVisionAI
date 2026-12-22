import { AtSign, X } from "lucide-react-native";
import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { inputsApi } from "../../services/inputs";
import type { InputStatus, InvestigationInput } from "../../types/investigation";
import { ApiError, errorText } from "../../utils/errors";
import { formatRelative } from "../../utils/format";
import { colors, fonts } from "../../utils/theme";
import { Badge, type BadgeTone, Button, ConfirmSheet, ErrorBox, FormField, LoadingState, Notice, styles } from "../ui";

type FormState =
  | { kind: "idle" }
  | { kind: "submitting" }
  | { kind: "success"; username: string }
  | { kind: "duplicate"; message: string }
  | { kind: "invalid"; message: string }
  | { kind: "error"; message: string };

const statusTones: Record<InputStatus, BadgeTone> = { PENDING: "warning", READY: "success", FAILED: "danger" };
// Usernames are prepared by OSINT discovery itself, so the states read as search progress (the web's labels).
const statusLabels: Record<InputStatus, string> = { PENDING: "Not searched yet", READY: "Searched", FAILED: "Search failed" };

interface UsernameSectionProps {
  investigationId: number;
  inputs: InvestigationInput[] | null;
  loading: boolean;
  error: ApiError | null;
  onRetry: () => void;
  /** After a username is added or removed: reload the workspace (status, counts, results). */
  onChanged: () => Promise<unknown>;
  /** After a removal (the web clears the "Added" and "Discovery finished" notices, now out of date). */
  onRemoved: () => void;
  /** Bumped on every removal: re-mounts the add form so its "Added @x" notice goes. */
  removals: number;
}

/** The web's "Usernames" card: add a username to search, see each one's search state, remove one. */
export function UsernameSection({ investigationId, inputs, loading, error, onRetry, onChanged, onRemoved, removals }: UsernameSectionProps) {
  const [toRemove, setToRemove] = useState<InvestigationInput | null>(null);
  const [removing, setRemoving] = useState(false);
  const [removeError, setRemoveError] = useState<string | null>(null);

  async function confirmRemove() {
    if (!toRemove) return;
    setRemoving(true);
    setRemoveError(null);
    try {
      await inputsApi.remove(investigationId, toRemove.id);
      setToRemove(null);
      onRemoved();
      await onChanged(); // its evidence and correlations are removed with it
    } catch (err) {
      setRemoveError(errorText(err));
    } finally {
      setRemoving(false);
    }
  }

  return (
    <View style={styles.card}>
      <View style={local.title}>
        <AtSign color={colors.textMuted} size={14} />
        <Text style={local.titleText} accessibilityRole="header">
          Usernames
        </Text>
      </View>
      <UsernameForm key={removals} investigationId={investigationId} onAdded={onChanged} />
      <View style={local.divider} />
      {loading && !inputs ? (
        <LoadingState label="Loading usernames..." />
      ) : error && !inputs ? (
        <>
          <ErrorBox title="Could not load usernames" message={error.message} />
          <Button label="Retry" variant="secondary" onPress={onRetry} />
        </>
      ) : inputs && inputs.length === 0 ? (
        <View style={local.empty}>
          <AtSign color={colors.textFaint} size={22} />
          <Text style={styles.body}>No usernames added yet.</Text>
          <Text style={[styles.muted, { textAlign: "center" }]}>Add a username to begin building this investigation.</Text>
        </View>
      ) : (
        inputs?.map((item) => (
          <View key={item.id} style={local.row}>
            <View style={{ flex: 1, gap: 6 }}>
              <Text style={local.username} numberOfLines={1}>
                @{item.input_value}
              </Text>
              <View style={local.meta}>
                <Badge label={statusLabels[item.status]} tone={statusTones[item.status]} />
                <Text style={styles.muted}>{item.input_type}</Text>
                <Text style={styles.muted}>Added {formatRelative(item.created_at)}</Text>
              </View>
            </View>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`Remove ${item.input_value}`}
              hitSlop={8}
              disabled={removing}
              onPress={() => {
                setRemoveError(null);
                setToRemove(item);
              }}
              style={local.remove}
            >
              <X color={colors.textFaint} size={18} />
            </Pressable>
          </View>
        ))
      )}
      <ConfirmSheet
        busyLabel="Removing..."
        visible={toRemove !== null}
        title="Remove username?"
        confirmLabel="Remove username"
        busy={removing}
        error={removeError}
        onConfirm={() => void confirmRemove()}
        onCancel={() => setToRemove(null)}
        message={
          <>
            <Text style={{ color: colors.text, fontFamily: fonts.mono }}>@{toRemove?.input_value}</Text> and its OSINT results,
            evidence and correlations will be removed from this investigation.
          </>
        }
      />
    </View>
  );
}

/** Validation is the backend's job (normalization, allowed characters, duplicates); this form shows its decision. */
function UsernameForm({ investigationId, onAdded }: { investigationId: number; onAdded: () => Promise<unknown> }) {
  const [username, setUsername] = useState("");
  const [state, setState] = useState<FormState>({ kind: "idle" });
  const submitting = state.kind === "submitting";

  async function submit() {
    if (submitting || !username.trim()) return;
    setState({ kind: "submitting" });
    try {
      const added = await inputsApi.addUsername(investigationId, username);
      setUsername("");
      setState({ kind: "success", username: added.input_value });
      void onAdded();
    } catch (err) {
      const message = errorText(err);
      const kind = err instanceof ApiError ? err.kind : "unknown";
      if (kind === "conflict") setState({ kind: "duplicate", message });
      else if (kind === "validation") setState({ kind: "invalid", message });
      else setState({ kind: "error", message });
    }
  }

  return (
    <View style={{ gap: 10 }}>
      <FormField
        label="Username"
        placeholder="e.g. john_doe_123"
        hint="Letters, digits, '.', '_' and '-'. Stored in lower case."
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="off"
        spellCheck={false}
        keyboardType="ascii-capable"
        returnKeyType="done"
        maxLength={100}
        value={username}
        onChangeText={(value) => {
          setUsername(value);
          if (!submitting) setState({ kind: "idle" });
        }}
        onSubmitEditing={() => void submit()}
      />
      <Button label={submitting ? "Adding..." : "Add Username"} onPress={() => void submit()} disabled={submitting || !username.trim()} />
      {state.kind === "success" && <Notice tone="success" title={`Added @${state.username}`} />}
      {state.kind === "duplicate" && <Notice tone="warning" title="Username already added" message={state.message} />}
      {state.kind === "invalid" && <ErrorBox title="Username not accepted" message={state.message} />}
      {state.kind === "error" && <ErrorBox title="Username not saved" message={state.message} />}
    </View>
  );
}

const local = StyleSheet.create({
  title: { flexDirection: "row", alignItems: "center", gap: 6 },
  titleText: { color: colors.text, fontSize: 14, fontWeight: "600" },
  divider: { height: 1, backgroundColor: colors.border, marginVertical: 4 },
  empty: { alignItems: "center", gap: 6, paddingVertical: 16 },
  row: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 8, borderTopWidth: 1, borderTopColor: colors.border },
  username: { color: colors.text, fontSize: 14, fontFamily: fonts.mono },
  meta: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: 8 },
  remove: { width: 40, height: 40, alignItems: "center", justifyContent: "center" },
});
