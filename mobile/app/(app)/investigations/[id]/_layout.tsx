import { router, Slot, Stack, useFocusEffect, useLocalSearchParams, usePathname } from "expo-router";
import { Ellipsis, Pencil, Trash2 } from "lucide-react-native";
import { type ReactNode, useCallback, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { Button, ConfirmSheet, ErrorBox, LoadingState, Screen, Sheet, StatusBadge, styles } from "../../../../components/ui";
import { WORKSPACE_SECTIONS, type WorkspaceSection } from "../../../../constants/workspace";
import { WorkspaceContext, type WorkspaceContextValue } from "../../../../context/workspaceContext";
import { useApiResource } from "../../../../hooks/useApiResource";
import { ApiError } from "../../../../services/api";
import { inputsApi } from "../../../../services/inputs";
import { investigationsApi, parseInvestigationId } from "../../../../services/investigations";
import { osintApi } from "../../../../services/osint";
import { errorText } from "../../../../utils/errors";
import { formatDateTime, formatRelative } from "../../../../utils/format";
import { colors } from "../../../../utils/theme";

const notFound = () => Promise.reject(new ApiError("Investigation not found", 404, "not_found"));

/**
 * One investigation's workspace: header, section tabs (same order as the web) and the section below.
 * Every section is its own route (/investigations/12, /investigations/12/images, ...), so deep links work.
 * The backend decides access: another user's id is a 404, shown as "not found"; nothing is read from a local cache.
 */
export default function InvestigationWorkspaceLayout() {
  const id = parseInvestigationId(useLocalSearchParams<{ id: string }>().id);
  const investigation = useApiResource(() => (id === null ? notFound() : investigationsApi.get(id)), [id]);
  const inputs = useApiResource(() => (id === null ? notFound() : inputsApi.list(id)), [id]);
  const discovery = useApiResource(() => (id === null ? notFound() : osintApi.status(id)), [id]);
  const [editing, setEditing] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const { reload: reloadInvestigation, setData: setInvestigation } = investigation;
  const { reload: reloadInputs } = inputs;
  const { reload: reloadDiscovery } = discovery;
  const refresh = useCallback(async () => {
    await Promise.all([reloadInvestigation(), reloadInputs(), reloadDiscovery()]);
  }, [reloadInvestigation, reloadInputs, reloadDiscovery]);

  // Back from a screen pushed over the workspace (later phases): show what changed. The first focus joins the
  // initial loads already in flight (useApiResource de-duplicates), so opening the workspace sends each request once.
  useFocusEffect(
    useCallback(() => {
      void refresh();
    }, [refresh]),
  );

  const data = investigation.data;
  const context: WorkspaceContextValue | null = data
    ? { investigation: data, setInvestigation, inputs, discovery, refresh, editing, setEditing }
    : null;

  async function handleDelete() {
    if (!data) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await investigationsApi.remove(data.id);
      setConfirmingDelete(false);
      router.dismissTo("/investigations"); // the list reloads when it regains focus
    } catch (err) {
      setDeleteError(errorText(err));
      setDeleting(false);
    }
  }

  if (!context) {
    const missing = investigation.error?.kind === "not_found";
    return (
      <Screen>
        <Stack.Screen options={{ title: missing ? "Not found" : "Investigation" }} />
        {investigation.loading ? (
          <LoadingState label="Loading investigation..." />
        ) : (
          <>
            <ErrorBox
              title={missing ? "Investigation not found" : "Could not load investigation"}
              message={missing ? "It may have been deleted, or it is not one of your investigations." : investigation.error?.message}
            />
            {!missing && <Button label="Retry" variant="secondary" onPress={() => void reloadInvestigation()} />}
            <Button label="Back to investigations" variant="secondary" onPress={() => router.dismissTo("/investigations")} />
          </>
        )}
      </Screen>
    );
  }

  const { investigation: current } = context;
  return (
    <WorkspaceContext.Provider value={context}>
      <Stack.Screen
        options={{
          title: current.name,
          headerRight: () => (
            <Pressable accessibilityRole="button" accessibilityLabel="More actions" hitSlop={10} onPress={() => setMenuOpen(true)}>
              <Ellipsis color={colors.text} size={22} />
            </Pressable>
          ),
        }}
      />
      <View style={local.header}>
        <View style={local.meta}>
          <StatusBadge status={current.status} />
          <Text style={[styles.muted, { flex: 1 }]} numberOfLines={2}>
            Created {formatDateTime(current.created_at)} · Updated {formatRelative(current.updated_at)}
          </Text>
        </View>
        <SectionTabs id={current.id} usernames={inputs.data?.length ?? 0} />
      </View>
      <Slot />

      <Sheet visible={menuOpen} title={current.name} onClose={() => setMenuOpen(false)}>
        <MenuItem
          icon={<Pencil color={colors.text} size={18} />}
          label="Edit investigation"
          onPress={() => {
            setMenuOpen(false);
            setEditing(true);
            router.replace({ pathname: "/investigations/[id]", params: { id: String(current.id) } });
          }}
        />
        <MenuItem
          icon={<Trash2 color={colors.danger} size={18} />}
          label="Delete investigation"
          danger
          onPress={() => {
            setMenuOpen(false);
            setDeleteError(null);
            setConfirmingDelete(true);
          }}
        />
        <Button label="Cancel" variant="secondary" onPress={() => setMenuOpen(false)} />
      </Sheet>
      <ConfirmSheet
        visible={confirmingDelete}
        title="Delete investigation?"
        confirmLabel="Delete investigation"
        busy={deleting}
        error={deleteError}
        onConfirm={() => void handleDelete()}
        onCancel={() => setConfirmingDelete(false)}
        message={
          <>
            <Text style={{ color: colors.text, fontWeight: "600" }}>{current.name}</Text> and all of its usernames, OSINT
            results, images and face data will be permanently deleted. This cannot be undone.
          </>
        }
      />
    </WorkspaceContext.Provider>
  );
}

function SectionTabs({ id, usernames }: { id: number; usernames: number }) {
  const active = usePathname().split("/")[3] ?? "overview";
  const open = (key: WorkspaceSection) =>
    // replace: switching sections is not history; Back leaves the workspace, like the header back button.
    key === "overview"
      ? router.replace({ pathname: "/investigations/[id]", params: { id: String(id) } })
      : router.replace({ pathname: "/investigations/[id]/[section]", params: { id: String(id), section: key } });

  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} accessibilityRole="tablist" contentContainerStyle={local.tabs}>
      {WORKSPACE_SECTIONS.map(({ key, label }) => {
        const selected = key === active;
        const count = key === "osint" && usernames > 0 ? usernames : null;
        return (
          <Pressable
            key={key}
            accessibilityRole="tab"
            accessibilityState={{ selected }}
            accessibilityLabel={label}
            onPress={() => open(key)}
            style={[local.tab, selected && local.tabSelected]}
          >
            <Text style={[local.tabText, selected && local.tabTextSelected]}>{label}</Text>
            {count !== null && <Text style={local.count}>{count}</Text>}
          </Pressable>
        );
      })}
    </ScrollView>
  );
}

function MenuItem({ icon, label, onPress, danger }: { icon: ReactNode; label: string; onPress: () => void; danger?: boolean }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} style={({ pressed }) => [local.menuItem, pressed && { opacity: 0.7 }]}>
      {icon}
      <Text style={[styles.body, danger && { color: "#fecaca" }]}>{label}</Text>
    </Pressable>
  );
}

const local = StyleSheet.create({
  header: { paddingTop: 4, gap: 10, borderBottomWidth: 1, borderBottomColor: colors.border, backgroundColor: colors.background },
  meta: { flexDirection: "row", alignItems: "center", gap: 10, paddingHorizontal: 20 },
  tabs: { paddingHorizontal: 12, gap: 4 },
  tab: { flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: 10, paddingVertical: 10, borderBottomWidth: 2, borderBottomColor: "transparent" },
  tabSelected: { borderBottomColor: colors.text },
  tabText: { color: colors.textMuted, fontSize: 14 },
  tabTextSelected: { color: colors.text, fontWeight: "600" },
  count: { color: colors.textSoft, fontSize: 11, backgroundColor: colors.surfaceStrong, borderRadius: 8, paddingHorizontal: 6, overflow: "hidden" },
  menuItem: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12 },
});
