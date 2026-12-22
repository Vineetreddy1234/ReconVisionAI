import { router, useLocalSearchParams } from "expo-router";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { CorrelationPanel } from "../../../../components/analysis/CorrelationPanel";
import { EvidencePanel } from "../../../../components/analysis/EvidencePanel";
import { InvestigationGraph } from "../../../../components/graph/InvestigationGraph";
import { styles } from "../../../../components/ui";
import { useWorkspace } from "../../../../context/workspaceContext";
import { colors } from "../../../../utils/theme";

// The web's Analysis views, in its order (InvestigationDetailPage VIEWS).
const VIEWS = [
  { key: "evidence", label: "Evidence" },
  { key: "correlations", label: "Correlations" },
  { key: "graph", label: "Graph" },
] as const;
type AnalysisView = (typeof VIEWS)[number]["key"];

/**
 * "Analysis": evidence, the deterministic correlations built from it (with human review) and the investigation graph.
 * The view is in the URL (?view=); `?view=graph&node=<node id>` selects a node ("Show in graph" from the timeline).
 */
export default function AnalysisScreen() {
  const { investigation, refresh } = useWorkspace();
  const { view: param, node } = useLocalSearchParams<{ view?: string; node?: string }>();
  const view: AnalysisView = VIEWS.some((item) => item.key === param) ? (param as AnalysisView) : "evidence";

  return (
    <SafeAreaView style={styles.screen} edges={["bottom"]}>
      <View style={local.segments} accessibilityRole="tablist" accessibilityLabel="Analysis views">
        {VIEWS.map(({ key, label }) => (
          <Pressable
            key={key}
            accessibilityRole="tab"
            accessibilityState={{ selected: view === key }}
            accessibilityLabel={label}
            onPress={() => router.setParams({ view: key })}
            style={[local.segment, view === key && local.selected]}
          >
            <Text style={[local.text, view === key && local.textSelected]}>{label}</Text>
          </Pressable>
        ))}
      </View>
      {view === "evidence" && (
        // A rebuild changes the investigation (updated_at) too: refresh the workspace (the correlation view reloads when opened).
        <EvidencePanel investigationId={investigation.id} investigationStatus={investigation.status} onProcessed={() => void refresh()} />
      )}
      {view === "correlations" && <CorrelationPanel investigationId={investigation.id} investigationStatus={investigation.status} />}
      {/* The node id is only looked up among the nodes the backend returned; nothing is requested with it. */}
      {view === "graph" && <InvestigationGraph investigationId={investigation.id} focusNodeId={typeof node === "string" ? node : null} />}
    </SafeAreaView>
  );
}

const local = StyleSheet.create({
  segments: { flexDirection: "row", margin: 20, marginBottom: 0, borderWidth: 1, borderColor: colors.border, borderRadius: 10, padding: 3 },
  segment: { flex: 1, alignItems: "center", paddingVertical: 9, borderRadius: 8 },
  selected: { backgroundColor: colors.surfaceStrong },
  text: { color: colors.textMuted, fontSize: 14, fontWeight: "500" },
  textSelected: { color: colors.text, fontWeight: "600" },
});
