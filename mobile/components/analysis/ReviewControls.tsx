import { Check, RotateCcw, X } from "lucide-react-native";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { REVIEW_LABELS, type ReviewStatus } from "../../types/correlation";
import { colors } from "../../utils/theme";
import { Badge, type BadgeTone, styles } from "../ui";

const STATUS_TONES: Record<ReviewStatus, BadgeTone> = { UNREVIEWED: "neutral", ACCEPTED: "success", DISMISSED: "warning" };

export function ReviewBadge({ status }: { status: ReviewStatus }) {
  return <Badge label={REVIEW_LABELS[status] ?? status} tone={STATUS_TONES[status] ?? "neutral"} />;
}

interface ReviewControlsProps {
  /** "Evidence" or "Correlation": buttons read "Accept Correlation" etc. Never "Confirm Identity". */
  noun: string;
  /** Names the item for screen readers ("Accept Evidence: @octocat"). */
  subject: string;
  status: ReviewStatus;
  busy: boolean;
  disabled: boolean;
  onChange: (status: ReviewStatus) => void;
}

/** Human review (the web's EvidenceReviewControls): accepting marks an item as useful; it does not establish identity. */
export function ReviewControls({ noun, subject, status, busy, disabled, onChange }: ReviewControlsProps) {
  const actions: [ReviewStatus, string, typeof Check][] = [
    ["ACCEPTED", `Accept ${noun}`, Check],
    ["DISMISSED", `Dismiss ${noun}`, X],
    ["UNREVIEWED", "Mark Unreviewed", RotateCcw],
  ];
  return (
    <View style={local.controls}>
      {actions
        .filter(([target]) => target !== status)
        .map(([target, label, Icon]) => (
          <Pressable
            key={target}
            accessibilityRole="button"
            accessibilityLabel={`${label}: ${subject}`}
            accessibilityState={{ disabled: busy || disabled, busy }}
            disabled={busy || disabled}
            onPress={() => onChange(target)}
            style={({ pressed }) => [local.control, target !== "UNREVIEWED" && local.secondary, (busy || disabled) && styles.buttonDisabled, pressed && styles.buttonPressed]}
          >
            <Icon color={target === "UNREVIEWED" ? colors.textMuted : colors.text} size={14} />
            <Text style={[local.controlText, target === "UNREVIEWED" && { color: colors.textMuted }]}>{label}</Text>
          </Pressable>
        ))}
    </View>
  );
}

export type StatusFilter = "ALL" | ReviewStatus;

const FILTERS: [StatusFilter, string][] = [
  ["ALL", "All"],
  ["UNREVIEWED", "Unreviewed"],
  ["ACCEPTED", "Accepted"],
  ["DISMISSED", "Dismissed"],
];

/** The web's review-status filter (All / Unreviewed / Accepted / Dismissed) as a segmented control. */
export function StatusFilterTabs({ label, value, onChange }: { label: string; value: StatusFilter; onChange: (value: StatusFilter) => void }) {
  return (
    <View style={local.segments} accessibilityRole="radiogroup" accessibilityLabel={label}>
      {FILTERS.map(([key, text]) => (
        <Pressable
          key={key}
          accessibilityRole="radio"
          accessibilityState={{ checked: value === key }}
          accessibilityLabel={`${label}: ${text}`}
          onPress={() => onChange(key)}
          style={[local.segment, value === key && local.segmentSelected]}
        >
          <Text style={[local.segmentText, value === key && local.segmentTextSelected]}>{text}</Text>
        </Pressable>
      ))}
    </View>
  );
}

/** The web's type <select> ("All types" + each type), as a row of chips. */
export function TypeFilter<T extends string>({ label, labels, value, onChange }: { label: string; labels: Record<T, string>; value: T | ""; onChange: (value: T | "") => void }) {
  const options: [T | "", string][] = [["", "All types"], ...(Object.entries(labels) as [T, string][])];
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }} accessibilityRole="radiogroup" accessibilityLabel={label}>
      {options.map(([key, text]) => (
        <Pressable
          key={key || "all"}
          accessibilityRole="radio"
          accessibilityState={{ checked: value === key }}
          accessibilityLabel={`${label}: ${text}`}
          onPress={() => onChange(key)}
          style={[local.chip, value === key && local.segmentSelected]}
        >
          <Text style={[local.segmentText, value === key && local.segmentTextSelected]}>{text}</Text>
        </Pressable>
      ))}
    </ScrollView>
  );
}

const local = StyleSheet.create({
  controls: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  control: { flexDirection: "row", alignItems: "center", gap: 6, minHeight: 40, paddingHorizontal: 12, borderRadius: 8 },
  // The web: Accept/Dismiss are secondary buttons, Mark Unreviewed a ghost one.
  secondary: { borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surfaceStrong },
  controlText: { color: colors.text, fontSize: 12, fontWeight: "500" },
  segments: { flexDirection: "row", borderWidth: 1, borderColor: colors.border, borderRadius: 10, padding: 3 },
  segment: { flex: 1, alignItems: "center", paddingVertical: 8, borderRadius: 8 },
  segmentSelected: { backgroundColor: colors.surfaceStrong },
  segmentText: { color: colors.textMuted, fontSize: 13, fontWeight: "500" },
  segmentTextSelected: { color: colors.text, fontWeight: "600" },
  chip: { paddingHorizontal: 12, paddingVertical: 8, borderWidth: 1, borderColor: colors.border, borderRadius: 999 },
});
