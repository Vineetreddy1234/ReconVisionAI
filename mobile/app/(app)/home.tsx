import { router } from "expo-router";
import { ArrowRight, AtSign, ChevronRight, FolderSearch, Images, type LucideIcon, ScanFace, UserSearch } from "lucide-react-native";
import type { ReactNode } from "react";
import { Pressable, Text, View } from "react-native";

import { Button, EmptyState, ErrorBox, LoadingState, Screen, StatusBadge, styles } from "../../components/ui";
import { useApiResource } from "../../hooks/useApiResource";
import { useCurrentUser } from "../../hooks/useAuth";
import { dashboardApi } from "../../services/investigations";
import { INVESTIGATION_STATUSES, type InvestigationStatus } from "../../types/investigation";
import { formatRelative, titleCase } from "../../utils/format";
import { colors } from "../../utils/theme";

// The web dashboard's status bar colours (frontend/src/pages/DashboardPage.tsx).
const statusBar: Record<InvestigationStatus, string> = {
  DRAFT: colors.textFaint,
  ACTIVE: "#34d399",
  COMPLETED: "#38bdf8",
  ARCHIVED: "#3f3f46",
};

/** The web's DashboardPage: totals, recent investigations and investigations by status. */
export default function HomeScreen() {
  const user = useCurrentUser();
  const { data, error, loading, reload } = useApiResource(() => dashboardApi.get(), []);
  const greeting = user.first_name || user.display_name;
  const newInvestigation = () => router.push("/investigations/new");

  return (
    <Screen edges={["top"]} refreshing={loading && !!data} onRefresh={() => void reload()}>
      <View style={{ flexDirection: "row", alignItems: "flex-end", gap: 12 }}>
        <View style={{ flex: 1, gap: 4 }}>
          <Text style={styles.title} accessibilityRole="header">
            {greeting ? `Welcome back, ${greeting}` : "Dashboard"}
          </Text>
          <Text style={styles.subtitle}>An overview of your investigations.</Text>
        </View>
      </View>
      {data && data.investigations > 0 && <Button label="New Investigation" onPress={newInvestigation} />}

      {loading && !data ? (
        <LoadingState label="Loading your dashboard..." />
      ) : error || !data ? (
        <>
          <ErrorBox title="Could not load the dashboard" message={error?.message} />
          <Button label="Retry" variant="secondary" onPress={() => void reload()} />
        </>
      ) : data.investigations === 0 ? (
        <View style={styles.card}>
          <EmptyState
            icon={<FolderSearch color={colors.textMuted} size={24} />}
            title="Start your first investigation"
            message="Add usernames and images, then run OSINT discovery and face analysis."
          >
            <Button label="New Investigation" onPress={newInvestigation} />
          </EmptyState>
        </View>
      ) : (
        <>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 12 }}>
            <Stat Icon={FolderSearch} label="Investigations" value={data.investigations}>
              {data.by_status.ACTIVE} active
            </Stat>
            <Stat Icon={AtSign} label="Usernames" value={data.usernames}>
              across all investigations
            </Stat>
            <Stat Icon={UserSearch} label="Profiles found" value={data.profiles_found}>
              by OSINT discovery
            </Stat>
            <Stat Icon={Images} label="Images" value={data.images}>
              <ScanFace color={colors.textFaint} size={12} /> {data.faces} {data.faces === 1 ? "face" : "faces"} detected
            </Stat>
          </View>

          <View style={[styles.card, { padding: 0, gap: 0, overflow: "hidden" }]}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 8, padding: 16 }}>
              <FolderSearch color={colors.textMuted} size={16} />
              <Text style={[styles.cardTitle, { flex: 1 }]}>Recent investigations</Text>
              <Pressable
                accessibilityRole="link"
                onPress={() => router.navigate("/investigations")}
                hitSlop={8}
                style={{ flexDirection: "row", alignItems: "center", gap: 4 }}
              >
                <Text style={{ color: colors.textMuted, fontSize: 12 }}>View all</Text>
                <ArrowRight color={colors.textMuted} size={14} />
              </Pressable>
            </View>
            {data.recent.map((item) => (
              <Pressable
                key={item.id}
                accessibilityRole="button"
                accessibilityLabel={`Open ${item.name}`}
                onPress={() => router.push({ pathname: "/investigations/[id]", params: { id: String(item.id) } })}
                style={({ pressed }) => [
                  { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 16, paddingVertical: 12, borderTopWidth: 1, borderTopColor: colors.border },
                  pressed && { backgroundColor: colors.surfaceStrong },
                ]}
              >
                <View style={{ flex: 1, minWidth: 0 }}>
                  <Text style={[styles.body, { fontWeight: "500" }]} numberOfLines={1}>
                    {item.name}
                  </Text>
                  <Text style={styles.muted}>Updated {formatRelative(item.updated_at)}</Text>
                </View>
                <StatusBadge status={item.status} />
                <ChevronRight color={colors.zinc600} size={16} />
              </Pressable>
            ))}
          </View>

          <View style={[styles.card, { gap: 16 }]}>
            <Text style={styles.cardTitle}>By status</Text>
            {INVESTIGATION_STATUSES.map((status) => {
              const count = data.by_status[status];
              return (
                <View key={status} style={{ gap: 6 }}>
                  <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                    <Text style={{ color: colors.textSoft, fontSize: 14 }}>{titleCase(status)}</Text>
                    <Text style={styles.body}>{count}</Text>
                  </View>
                  <View style={{ height: 6, borderRadius: 3, backgroundColor: colors.panel, overflow: "hidden" }}>
                    <View style={{ height: 6, borderRadius: 3, backgroundColor: statusBar[status], width: `${(count / data.investigations) * 100}%` }} />
                  </View>
                </View>
              );
            })}
          </View>
        </>
      )}
    </Screen>
  );
}

function Stat({ Icon, label, value, children }: { Icon: LucideIcon; label: string; value: number; children: ReactNode }) {
  return (
    // Two per row, like the web on small screens.
    <View style={[styles.card, { flexBasis: "47%", flexGrow: 1, padding: 14, gap: 6 }]}>
      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
        <Text style={styles.muted}>{label}</Text>
        <Icon color={colors.textFaint} size={16} />
      </View>
      <Text style={{ color: colors.title, fontSize: 28, fontWeight: "600" }}>{value}</Text>
      <Text style={styles.muted} numberOfLines={1}>
        {children}
      </Text>
    </View>
  );
}
