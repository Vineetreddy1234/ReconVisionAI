import { useCallback, useMemo, useState } from "react";
import { FlatList, KeyboardAvoidingView, Platform, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { DiscoveryPanel } from "../../../../components/osint/DiscoveryPanel";
import { ProfileCard } from "../../../../components/osint/ProfileCard";
import { ProfileSheet } from "../../../../components/osint/ProfileSheet";
import { orderProfiles } from "../../../../components/osint/profiles";
import { UsernameSection } from "../../../../components/osint/UsernameSection";
import { ErrorBox, styles } from "../../../../components/ui";
import { useWorkspace } from "../../../../context/workspaceContext";
import { useApiResource } from "../../../../hooks/useApiResource";
import { osintApi } from "../../../../services/osint";
import type { ProfileSummary } from "../../../../types/osint";

/** "Usernames & OSINT": the usernames to search, discovery, and the discovered profiles (a virtualized list). */
export default function UsernamesOsintScreen() {
  const { investigation, inputs, discovery, refresh } = useWorkspace();
  const id = investigation.id;
  const profiles = useApiResource(() => osintApi.profiles(id), [id]);
  const [refreshing, setRefreshing] = useState(false);
  const [removals, setRemovals] = useState(0);
  const [opened, setOpened] = useState<ProfileSummary | null>(null);

  const { reload: reloadProfiles } = profiles;
  // Usernames and discovery change the investigation's status, the input states and the results: reload together.
  const refreshAll = useCallback(() => Promise.all([refresh(), reloadProfiles()]), [refresh, reloadProfiles]);
  const ordered = useMemo(() => orderProfiles(profiles.data?.items ?? []), [profiles.data]);
  const open = useCallback((profile: ProfileSummary) => setOpened(profile), []);

  async function pullToRefresh() {
    setRefreshing(true);
    await refreshAll();
    setRefreshing(false);
  }

  const status = discovery.data?.status;
  const header = (
    <View style={{ gap: 14, marginBottom: 14 }}>
      <UsernameSection
        investigationId={id}
        inputs={inputs.data}
        loading={inputs.loading}
        error={inputs.error}
        onRetry={() => void inputs.reload()}
        onChanged={refreshAll}
        onRemoved={() => setRemovals((count) => count + 1)}
        removals={removals}
      />
      <DiscoveryPanel investigationId={id} investigationStatus={investigation.status} discovery={discovery} onDiscovered={refreshAll} removals={removals} />
      {profiles.error && <ErrorBox title="Could not load discovered profiles" message={profiles.error.message} />}
    </View>
  );

  return (
    <SafeAreaView style={styles.screen} edges={["bottom"]}>
      <KeyboardAvoidingView style={styles.screen} behavior={Platform.OS === "ios" ? "padding" : "height"}>
        <FlatList
          data={ordered}
          keyExtractor={(profile) => String(profile.id)}
          renderItem={({ item }) => <ProfileCard profile={item} onOpen={open} />}
          ItemSeparatorComponent={Separator}
          ListHeaderComponent={header}
          ListEmptyComponent={
            !profiles.error && profiles.data && status && status !== "NOT_RUN" && status !== "FAILED" ? (
              <Text style={[styles.muted, { fontSize: 14 }]}>No public profiles found for these usernames on the checked sources.</Text>
            ) : null
          }
          ListFooterComponent={
            profiles.data && profiles.data.total > profiles.data.items.length ? (
              <Text style={[styles.muted, { marginTop: 12 }]}>
                Showing {profiles.data.items.length} of {profiles.data.total} profiles.
              </Text>
            ) : null
          }
          contentContainerStyle={{ padding: 20 }}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="interactive"
          refreshing={refreshing}
          onRefresh={() => void pullToRefresh()}
        />
      </KeyboardAvoidingView>
      <ProfileSheet profile={opened} onClose={() => setOpened(null)} />
    </SafeAreaView>
  );
}

function Separator() {
  return <View style={{ height: 12 }} />;
}
