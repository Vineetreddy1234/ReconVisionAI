import { router, useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { ChevronRight, FolderSearch, Search, Trash2 } from "lucide-react-native";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import { Button, ConfirmSheet, EmptyState, ErrorBox, LoadingState, Screen, StatusBadge, styles } from "../../../components/ui";
import { useApiResource } from "../../../hooks/useApiResource";
import { investigationsApi } from "../../../services/investigations";
import type { Investigation } from "../../../types/investigation";
import { errorText } from "../../../utils/errors";
import { formatDateTime, formatRelative } from "../../../utils/format";
import { colors } from "../../../utils/theme";

export default function InvestigationListScreen() {
  const { data, error, loading, reload } = useApiResource(() => investigationsApi.list(), []);
  const [refreshing, setRefreshing] = useState(false);
  const [query, setQuery] = useState("");
  const [toDelete, setToDelete] = useState<Investigation | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const needle = query.trim().toLowerCase();
  // ponytail: filters the loaded page only, like the web; move to a server-side ?q= when lists outgrow one page.
  const visible = data?.items.filter((item) => item.name.toLowerCase().includes(needle)) ?? [];

  // Refresh whenever the list (re)gains focus, e.g. back from create/workspace. On first focus this joins
  // the initial load instead of sending a second request (useApiResource de-duplicates).
  useFocusEffect(
    useCallback(() => {
      void reload();
    }, [reload]),
  );

  async function refresh() {
    setRefreshing(true);
    await reload();
    setRefreshing(false);
  }

  async function confirmDelete() {
    if (!toDelete) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await investigationsApi.remove(toDelete.id);
      setToDelete(null);
      await reload();
    } catch (err) {
      setDeleteError(errorText(err));
    } finally {
      setDeleting(false);
    }
  }

  const newButton = <Button label="New Investigation" onPress={() => router.push("/investigations/new")} />;

  return (
    <Screen refreshing={refreshing} onRefresh={() => void refresh()}>
      <Text style={styles.subtitle}>Manage your investigations. Only you can see them.</Text>
      {loading && !data ? (
        <LoadingState label="Loading investigations..." />
      ) : error && !data ? (
        <>
          <ErrorBox title="Could not load investigations" message={error.message} />
          <Button label="Retry" variant="secondary" onPress={() => void reload()} />
        </>
      ) : data && data.items.length === 0 ? (
        <EmptyState
          icon={<FolderSearch color={colors.textMuted} size={22} />}
          title="No investigations yet"
          message="Create one to start adding usernames."
        >
          <View style={{ alignSelf: "stretch", marginTop: 8 }}>{newButton}</View>
        </EmptyState>
      ) : (
        data && (
          <>
            {newButton}
            {error && (
              // A failed refresh keeps the list already shown.
              <>
                <ErrorBox title="Could not load investigations" message={error.message} />
                <Button label="Retry" variant="secondary" onPress={() => void reload()} />
              </>
            )}
            <View style={local.search}>
              <Search color={colors.textFaint} size={16} />
              <TextInput
                accessibilityLabel="Search investigations"
                placeholder="Search investigations..."
                placeholderTextColor={colors.textFaint}
                value={query}
                onChangeText={setQuery}
                autoCapitalize="none"
                autoCorrect={false}
                returnKeyType="search"
                style={local.searchInput}
              />
            </View>
            {visible.length === 0 ? (
              <Text style={[styles.muted, { textAlign: "center", paddingVertical: 24 }]}>No investigations match &quot;{query}&quot;.</Text>
            ) : (
              visible.map((item) => (
                <InvestigationCard
                  key={item.id}
                  item={item}
                  onDelete={() => {
                    setDeleteError(null);
                    setToDelete(item);
                  }}
                />
              ))
            )}
            {data.total > data.items.length && (
              <Text style={styles.muted}>
                Showing {data.items.length} of {data.total}.
              </Text>
            )}
          </>
        )
      )}
      <ConfirmSheet
        visible={toDelete !== null}
        title="Delete investigation?"
        confirmLabel="Delete investigation"
        busy={deleting}
        error={deleteError}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setToDelete(null)}
        message={
          <>
            <Text style={{ color: colors.text, fontWeight: "600" }}>{toDelete?.name}</Text> and all of its usernames, OSINT
            results, images and face data will be permanently deleted. This cannot be undone.
          </>
        }
      />
    </Screen>
  );
}

function InvestigationCard({ item, onDelete }: { item: Investigation; onDelete: () => void }) {
  return (
    <View style={[styles.card, local.row]}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`Open ${item.name}`}
        onPress={() => router.push({ pathname: "/investigations/[id]", params: { id: String(item.id) } })}
        style={({ pressed }) => [local.open, pressed && { opacity: 0.7 }]}
      >
        <View style={local.icon}>
          <FolderSearch color={colors.textMuted} size={18} />
        </View>
        <View style={{ flex: 1, gap: 6 }}>
          <Text style={[styles.body, { fontWeight: "600" }]} numberOfLines={2}>
            {item.name}
          </Text>
          <StatusBadge status={item.status} />
          <Text style={styles.muted} numberOfLines={2}>
            Created {formatDateTime(item.created_at)} · Updated {formatRelative(item.updated_at)}
          </Text>
        </View>
        <ChevronRight color={colors.textFaint} size={18} />
      </Pressable>
      <Pressable accessibilityRole="button" accessibilityLabel={`Delete ${item.name}`} onPress={onDelete} hitSlop={8} style={local.delete}>
        <Trash2 color={colors.textFaint} size={18} />
      </Pressable>
    </View>
  );
}

const local = StyleSheet.create({
  search: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 10,
    paddingHorizontal: 12,
    backgroundColor: "rgba(0,0,0,0.25)",
  },
  searchInput: { flex: 1, color: colors.text, fontSize: 14, paddingVertical: 10 },
  row: { flexDirection: "row", alignItems: "center", padding: 0, gap: 0 },
  open: { flex: 1, flexDirection: "row", alignItems: "center", gap: 12, padding: 14 },
  icon: { width: 38, height: 38, borderRadius: 10, borderWidth: 1, borderColor: colors.border, alignItems: "center", justifyContent: "center" },
  delete: { paddingHorizontal: 14, alignSelf: "stretch", justifyContent: "center", borderLeftWidth: 1, borderLeftColor: colors.border },
});
