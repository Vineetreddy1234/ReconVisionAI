import {
  AtSign,
  CheckCheck,
  FileCheck,
  Fingerprint,
  FolderPlus,
  GitCompare,
  Globe,
  ImageIcon,
  Link2,
  ListChecks,
  ScanFace,
  Search,
  Share2,
} from "lucide-react-native";
import { memo, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { ENTITY_NODE, type TimelineEvent as Event, type TimelineEventType } from "../../types/timeline";
import { colors } from "../../utils/theme";
import { styles } from "../ui";

const ICONS: Record<TimelineEventType, typeof AtSign> = {
  INVESTIGATION_CREATED: FolderPlus,
  USERNAME_ADDED: AtSign,
  INPUT_PROCESSED: ListChecks,
  PROFILE_DISCOVERED: Globe,
  IMAGE_UPLOADED: ImageIcon,
  IMAGE_PROCESSED: ImageIcon,
  FACE_DETECTED: ScanFace,
  EMBEDDING_GENERATED: Fingerprint,
  SIMILARITY_SEARCHED: Search,
  SIMILARITY_RESULT_CREATED: GitCompare,
  EVIDENCE_CREATED: FileCheck,
  EVIDENCE_REVIEWED: CheckCheck,
  CORRELATION_CREATED: Link2,
  CORRELATION_REVIEWED: CheckCheck,
};

const LONG = 140;

/** The backend's timestamp shown in the device's local time (as the web does); never changed or re-sorted. */
export const eventTime = (iso: string) => new Date(iso).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });

/** The graph node that shows an event's record: "<node type>:<the backend's entity id>" (the web's ENTITY_NODE). */
export function eventNodeId(event: Event): string | null {
  const type = event.entity_type ? ENTITY_NODE[event.entity_type] : undefined;
  return type && event.entity_id !== null ? `${type}:${event.entity_id}` : null;
}

/** One stored event (the web's TimelineEvent): time, title, entity type, description (More/Less), Show in graph. */
export const TimelineEventRow = memo(function TimelineEventRow({ event, onShowInGraph }: { event: Event; onShowInGraph: (nodeId: string) => void }) {
  const [expanded, setExpanded] = useState(false);
  const Icon = ICONS[event.event_type] ?? ListChecks;
  const description = event.description ?? "";
  const long = description.length > LONG;
  const nodeId = eventNodeId(event);
  const time = eventTime(event.occurred_at);
  return (
    <View style={local.row} accessibilityLabel={`${event.title} at ${time}`}>
      <View style={local.icon}>
        <Icon color={colors.textMuted} size={14} />
      </View>
      <View style={{ flex: 1, gap: 3 }}>
        <View style={local.titleRow}>
          <Text style={local.time}>{time}</Text>
          <Text style={[styles.body, { fontWeight: "600", fontSize: 14 }]}>{event.title}</Text>
          {event.entity_type ? <Text style={local.entity}>{event.entity_type.replace("_", " ")}</Text> : null}
        </View>
        {description ? (
          <Text style={styles.muted}>
            {long && !expanded ? `${description.slice(0, LONG)}…` : description}{" "}
            {long ? (
              <Text accessibilityRole="button" accessibilityState={{ expanded }} onPress={() => setExpanded(!expanded)} style={{ color: colors.textSoft }}>
                {expanded ? "Less" : "More"}
              </Text>
            ) : null}
          </Text>
        ) : null}
        {nodeId ? (
          <Pressable accessibilityRole="button" accessibilityLabel={`Show in graph: ${event.title}`} onPress={() => onShowInGraph(nodeId)} style={local.show} hitSlop={6}>
            <Share2 color={colors.textMuted} size={12} />
            <Text style={[styles.muted, { color: colors.textMuted }]}>Show in graph</Text>
          </Pressable>
        ) : null}
      </View>
    </View>
  );
});

const local = StyleSheet.create({
  row: { flexDirection: "row", gap: 12, paddingVertical: 8 },
  icon: { width: 30, height: 30, borderRadius: 15, borderWidth: 1, borderColor: colors.border, alignItems: "center", justifyContent: "center", backgroundColor: colors.panel },
  titleRow: { flexDirection: "row", flexWrap: "wrap", alignItems: "baseline", columnGap: 8 },
  time: { color: colors.textFaint, fontSize: 12, fontVariant: ["tabular-nums"] },
  entity: { color: colors.textFaint, fontSize: 11, letterSpacing: 0.6 },
  show: { flexDirection: "row", alignItems: "center", gap: 4, alignSelf: "flex-start", minHeight: 32 },
});
