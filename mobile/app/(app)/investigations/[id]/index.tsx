import { router } from "expo-router";
import { ArrowRight, FileText } from "lucide-react-native";
import { type ReactNode, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { Button, ErrorBox, FormField, Screen, styles } from "../../../../components/ui";
import type { WorkspaceSection } from "../../../../constants/workspace";
import { useWorkspace } from "../../../../context/workspaceContext";
import { investigationsApi } from "../../../../services/investigations";
import { INVESTIGATION_STATUSES, type Investigation, type InvestigationStatus } from "../../../../types/investigation";
import { errorText } from "../../../../utils/errors";
import { formatDateTime, titleCase } from "../../../../utils/format";
import { colors } from "../../../../utils/theme";

/** The Overview section: the web's Overview (description, where to go next, details) or its edit form. */
export default function OverviewScreen() {
  const { investigation, inputs, discovery, refresh, editing, setEditing, setInvestigation } = useWorkspace();
  const [refreshing, setRefreshing] = useState(false);

  async function pullToRefresh() {
    setRefreshing(true);
    await refresh();
    setRefreshing(false);
  }

  if (editing) {
    return (
      <Screen>
        <EditInvestigationForm
          investigation={investigation}
          onCancel={() => setEditing(false)}
          onSaved={(updated) => {
            setInvestigation(updated);
            setEditing(false);
            void discovery.reload(); // status affects whether discovery is allowed
          }}
        />
      </Screen>
    );
  }

  const open = (section: WorkspaceSection) =>
    router.replace({ pathname: "/investigations/[id]/[section]", params: { id: String(investigation.id), section } });
  const usernames = inputs.data?.length ?? 0;
  const searched = discovery.data?.searched_inputs ?? 0;
  const profilesFound = discovery.data?.profiles_found ?? 0;
  const countsError = inputs.error ?? discovery.error;

  return (
    <Screen refreshing={refreshing} onRefresh={() => void pullToRefresh()}>
      {countsError && <ErrorBox title="Could not load the latest counts" message={countsError.message} />}

      <View style={styles.card}>
        <CardTitle icon={<FileText color={colors.textMuted} size={14} />}>Description</CardTitle>
        <Text style={[styles.body, { color: colors.textSoft }]}>{investigation.description || "No description."}</Text>
      </View>

      <View style={[styles.card, { paddingHorizontal: 0, paddingBottom: 0 }]}>
        <View style={{ paddingHorizontal: 16 }}>
          <CardTitle>Where to go next</CardTitle>
        </View>
        <NextStep title="Usernames & OSINT" done={usernames > 0} onPress={() => open("osint")}>
          {usernames === 0
            ? "Add the usernames to investigate, then run OSINT discovery."
            : `${usernames} ${usernames === 1 ? "username" : "usernames"}, ${searched} searched, ${profilesFound} ${profilesFound === 1 ? "profile" : "profiles"} found.`}
        </NextStep>
        <NextStep title="Images & Faces" onPress={() => open("images")}>
          Upload images, then find which discovered profiles match them.
        </NextStep>
        <NextStep title="Analysis" onPress={() => open("analysis")}>
          Review the evidence and correlations the system builds from your results.
        </NextStep>
      </View>

      <View style={styles.card}>
        <CardTitle>Details</CardTitle>
        <Detail label="Status">{titleCase(investigation.status)}</Detail>
        <Detail label="Created">{formatDateTime(investigation.created_at)}</Detail>
        <Detail label="Last updated">{formatDateTime(investigation.updated_at)}</Detail>
        <Detail label="Completed">{formatDateTime(investigation.completed_at)}</Detail>
      </View>
    </Screen>
  );
}

function CardTitle({ icon, children }: { icon?: ReactNode; children: string }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: 6, marginBottom: 2 }}>
      {icon}
      <Text style={local.cardTitle} accessibilityRole="header">
        {children}
      </Text>
    </View>
  );
}

function NextStep({ title, children, onPress, done }: { title: string; children: string; onPress: () => void; done?: boolean }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={title}
      accessibilityHint={children}
      onPress={onPress}
      style={({ pressed }) => [local.step, pressed && { backgroundColor: colors.surface }]}
    >
      <View style={[local.dot, { backgroundColor: done ? colors.success : "#52525b" }]} />
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={[styles.body, { fontWeight: "600", fontSize: 14 }]}>{title}</Text>
        <Text style={styles.muted}>{children}</Text>
      </View>
      <ArrowRight color={colors.textFaint} size={16} />
    </Pressable>
  );
}

function Detail({ label, children }: { label: string; children: string }) {
  return (
    <View style={{ gap: 2, marginTop: 4 }}>
      <Text style={styles.muted}>{label}</Text>
      <Text style={styles.body}>{children}</Text>
    </View>
  );
}

interface EditFormProps {
  investigation: Investigation;
  onCancel: () => void;
  onSaved: (updated: Investigation) => void;
}

function EditInvestigationForm({ investigation, onCancel, onSaved }: EditFormProps) {
  const [name, setName] = useState(investigation.name);
  const [description, setDescription] = useState(investigation.description ?? "");
  const [status, setStatus] = useState<InvestigationStatus>(investigation.status);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function handleSave() {
    setSaving(true);
    setError(null);
    try {
      onSaved(await investigationsApi.update(investigation.id, { name: name.trim(), description: description.trim() || null, status }));
    } catch (err) {
      setError(errorText(err));
      setSaving(false);
    }
  }

  return (
    <>
      <Text style={local.cardTitle} accessibilityRole="header">
        Edit investigation
      </Text>
      {error && <ErrorBox title="Could not save changes" message={error} />}
      <FormField label="Name" value={name} onChangeText={setName} maxLength={200} />
      <FormField label="Description" value={description} onChangeText={setDescription} maxLength={5000} multiline />
      <View style={styles.field}>
        <Text style={styles.fieldLabel}>Status</Text>
        <View style={local.statuses} accessibilityRole="radiogroup" accessibilityLabel="Status">
          {INVESTIGATION_STATUSES.map((value) => {
            const selected = value === status;
            return (
              <Pressable
                key={value}
                accessibilityRole="radio"
                accessibilityState={{ checked: selected }}
                accessibilityLabel={titleCase(value)}
                onPress={() => setStatus(value)}
                style={[local.status, selected && local.statusSelected]}
              >
                <Text style={[styles.body, { fontSize: 14 }, selected && { color: colors.background, fontWeight: "600" }]}>{titleCase(value)}</Text>
              </Pressable>
            );
          })}
        </View>
      </View>
      <Button label={saving ? "Saving..." : "Save"} onPress={() => void handleSave()} loading={saving} disabled={!name.trim()} />
      <Button label="Cancel" variant="secondary" onPress={onCancel} disabled={saving} />
    </>
  );
}

const local = StyleSheet.create({
  cardTitle: { color: colors.text, fontSize: 14, fontWeight: "600" },
  step: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 16, paddingVertical: 12, borderTopWidth: 1, borderTopColor: colors.border },
  dot: { width: 8, height: 8, borderRadius: 4 },
  statuses: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  status: { borderWidth: 1, borderColor: colors.border, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8 },
  statusSelected: { backgroundColor: colors.text, borderColor: colors.text },
});
