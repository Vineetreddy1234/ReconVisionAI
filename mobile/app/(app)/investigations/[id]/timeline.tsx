import { router } from "expo-router";
import { History, RefreshCw } from "lucide-react-native";
import { useCallback, useMemo, useRef, useState } from "react";
import { ActivityIndicator, FlatList, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { LoadMore } from "../../../../components/analysis/EvidencePanel";
import { TimelineEventRow } from "../../../../components/timeline/TimelineEvent";
import { Button, ErrorBox, LoadingState, Notice, styles } from "../../../../components/ui";
import { useWorkspace } from "../../../../context/workspaceContext";
import { usePagedList } from "../../../../hooks/usePagedList";
import { graphApi } from "../../../../services/graph";
import { isClosed } from "../../../../types/investigation";
import { TIMELINE_CATEGORIES, type TimelineEvent, type TimelineSync } from "../../../../types/timeline";
import { errorText } from "../../../../utils/errors";
import { colors } from "../../../../utils/theme";

// The web's page size; "Load more" asks the backend for the next page (page/page_size).
const PAGE_SIZE = 20;

type DateRange = "all" | "today" | "week";
const DATE_RANGES: [DateRange, string][] = [
  ["all", "All time"],
  ["today", "Today"],
  ["week", "Last 7 days"],
];

/** The web's rangeStart: start of the period as an ISO timestamp (local midnight for "today"), or undefined. */
function rangeStart(range: DateRange, now = new Date()): string | undefined {
  if (range === "all") return undefined;
  const start = new Date(now);
  if (range === "today") start.setHours(0, 0, 0, 0);
  else start.setTime(now.getTime() - 7 * 86400_000);
  return start.toISOString();
}

/** The web's day headers: "Today", "Yesterday", or the date (device-local days, as on the web). */
function dayLabel(iso: string, now = new Date()): string {
  const day = new Date(iso);
  const today = new Date(now);
  today.setHours(0, 0, 0, 0);
  const start = new Date(day);
  start.setHours(0, 0, 0, 0);
  const diff = Math.round((today.getTime() - start.getTime()) / 86400_000);
  return diff === 0 ? "Today" : diff === 1 ? "Yesterday" : day.toLocaleDateString(undefined, { dateStyle: "medium" });
}

type Row = { kind: "day"; key: string; label: string } | { kind: "event"; key: string; event: TimelineEvent };

/** "Investigation Timeline": what happened, newest first, from the server's stored events (nothing is created here). */
export default function TimelineScreen() {
  const { investigation } = useWorkspace();
  const id = investigation.id;
  const [category, setCategory] = useState("All");
  const [range, setRange] = useState<DateRange>("all");
  const [syncing, setSyncing] = useState(false);
  const inFlight = useRef(false);
  const [lastSync, setLastSync] = useState<TimelineSync | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const closed = isClosed(investigation.status);
  const filtered = category !== "All" || range !== "all";

  const timeline = usePagedList(
    (offset) =>
      graphApi
        .timeline(id, {
          page: Math.floor(offset / PAGE_SIZE) + 1,
          pageSize: PAGE_SIZE,
          eventTypes: category === "All" ? [] : TIMELINE_CATEGORIES[category],
          from: rangeStart(range),
        })
        .then((page) => ({ items: page.items, total: page.total })),
    [id, category, range],
  );
  const { reload } = timeline;

  // Consecutive events under a day header (events arrive newest first; the backend's order is kept).
  const rows = useMemo(() => {
    const out: Row[] = [];
    let last: string | null = null;
    for (const event of timeline.items ?? []) {
      const label = dayLabel(event.occurred_at);
      if (label !== last) out.push({ kind: "day", key: `day-${out.length}-${label}`, label });
      last = label;
      out.push({ kind: "event", key: `event-${event.id}`, event });
    }
    return out;
  }, [timeline.items]);

  const showInGraph = useCallback(
    (nodeId: string) => router.replace({ pathname: "/investigations/[id]/analysis", params: { id: String(id), view: "graph", node: nodeId } }),
    [id],
  );

  async function handleSync() {
    if (inFlight.current) return;
    inFlight.current = true;
    setSyncing(true);
    setSyncError(null);
    try {
      setLastSync(await graphApi.syncTimeline(id));
      await reload();
    } catch (err) {
      setSyncError(errorText(err));
    } finally {
      inFlight.current = false;
      setSyncing(false);
    }
  }

  async function pullToRefresh() {
    setRefreshing(true);
    await reload();
    setRefreshing(false);
  }

  const header = (
    <View style={{ gap: 14, marginBottom: 14 }}>
      <View style={local.header}>
        <View style={local.title}>
          <History color={colors.textMuted} size={14} />
          <Text style={local.titleText} accessibilityRole="header">
            Investigation Timeline
          </Text>
        </View>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Sync Timeline"
          accessibilityState={{ disabled: syncing || closed, busy: syncing }}
          disabled={syncing || closed}
          onPress={() => void handleSync()}
          style={[local.tool, (syncing || closed) && styles.buttonDisabled]}
        >
          {syncing ? <ActivityIndicator size="small" color={colors.text} /> : <RefreshCw color={colors.text} size={14} />}
          <Text style={local.toolText}>Sync Timeline</Text>
        </Pressable>
      </View>
      <Text style={styles.muted}>
        Events are recorded from this investigation&apos;s stored records, using each record&apos;s own time. Actions are added automatically; Sync
        Timeline backfills records created before the timeline existed.
      </Text>
      {closed && <Notice tone="warning" title={`This investigation is ${investigation.status.toLowerCase()}; the timeline is read-only.`} />}
      {syncError && <ErrorBox title="Could not sync the timeline" message={syncError} />}
      {lastSync && (
        <Notice
          tone="success"
          title="Timeline synchronized."
          message={`${lastSync.created} new event${lastSync.created === 1 ? "" : "s"}, ${lastSync.existing} already recorded.`}
        />
      )}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }} accessibilityRole="radiogroup" accessibilityLabel="Timeline category">
        {["All", ...Object.keys(TIMELINE_CATEGORIES)].map((name) => (
          <Chip key={name} label={name} group="Timeline category" selected={category === name} onPress={() => setCategory(name)} />
        ))}
      </ScrollView>
      <View style={{ flexDirection: "row", gap: 6 }} accessibilityRole="radiogroup" accessibilityLabel="Timeline period">
        {DATE_RANGES.map(([value, label]) => (
          <Chip key={value} label={label} group="Timeline period" selected={range === value} onPress={() => setRange(value)} />
        ))}
      </View>
      {timeline.items && (
        <Text style={styles.muted}>
          {timeline.total} event{timeline.total === 1 ? "" : "s"}
        </Text>
      )}
      {timeline.error && (
        <>
          <ErrorBox title="Unable to load timeline." message={timeline.error.message} />
          <Button label="Retry" variant="secondary" onPress={() => void reload()} />
        </>
      )}
      {!timeline.items && !timeline.error && <LoadingState label="Loading investigation timeline..." />}
      {timeline.items && timeline.items.length === 0 && !timeline.error && <Notice title={filtered ? "No events match this filter." : "No timeline events yet."} />}
    </View>
  );

  return (
    <SafeAreaView style={styles.screen} edges={["bottom"]}>
      <FlatList
        data={rows}
        keyExtractor={(row) => row.key}
        renderItem={({ item }) =>
          item.kind === "day" ? (
            <Text style={local.day} accessibilityRole="header">
              {item.label.toUpperCase()}
            </Text>
          ) : (
            <TimelineEventRow event={item.event} onShowInGraph={showInGraph} />
          )
        }
        ListHeaderComponent={header}
        ListFooterComponent={
          timeline.items && timeline.items.length > 0 && !timeline.hasMore ? (
            <Text style={[styles.muted, { marginTop: 12 }]}>All {timeline.total} events shown.</Text>
          ) : (
            <LoadMore list={timeline} noun="events" />
          )
        }
        contentContainerStyle={{ padding: 20 }}
        initialNumToRender={12}
        refreshing={refreshing}
        onRefresh={() => void pullToRefresh()}
      />
    </SafeAreaView>
  );
}

function Chip({ label, group, selected, onPress }: { label: string; group: string; selected: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityState={{ checked: selected }}
      accessibilityLabel={`${group}: ${label}`}
      onPress={onPress}
      style={[local.chip, selected && local.chipOn]}
    >
      <Text style={[local.chipText, selected && { color: colors.text, fontWeight: "600" }]}>{label}</Text>
    </Pressable>
  );
}

const local = StyleSheet.create({
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8 },
  title: { flexDirection: "row", alignItems: "center", gap: 6, flexShrink: 1 },
  titleText: { color: colors.text, fontSize: 14, fontWeight: "600" },
  tool: { flexDirection: "row", alignItems: "center", gap: 6, minHeight: 40, paddingHorizontal: 12, borderWidth: 1, borderColor: colors.border, borderRadius: 8, backgroundColor: colors.surfaceStrong }, // the web secondary button
  toolText: { color: colors.text, fontSize: 12, fontWeight: "500" },
  chip: { paddingHorizontal: 12, paddingVertical: 8, borderWidth: 1, borderColor: colors.border, borderRadius: 999 },
  chipOn: { borderColor: colors.textMuted, backgroundColor: colors.surfaceStrong },
  chipText: { color: colors.textMuted, fontSize: 13 },
  day: { color: colors.textMuted, fontSize: 12, fontWeight: "600", letterSpacing: 0.8, marginTop: 10, marginBottom: 4 },
});
