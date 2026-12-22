import { ExternalLink } from "lucide-react-native";
import { Linking, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { NODE_TYPE_LABELS, type GraphEdge, type GraphNode } from "../../types/graph";
import { colors } from "../../utils/theme";
import { isHttpsUrl } from "../osint/profiles";
import { Button, Sheet, styles } from "../ui";

// The web hides notice/weak/directed. The mobile app also hides `model` (similarity nodes carry the model name),
// matching the rest of the product, which keeps implementation details out of the UI.
const HIDDEN_KEYS = new Set(["notice", "weak", "directed", "model", "model_name", "model_version", "metric", "threshold"]);
const NOTICE = "Potential correlation · Requires human verification";

function show(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : value.toFixed(2);
  if (Array.isArray(value)) return value.join(", ");
  return String(value);
}

function Rows({ data }: { data: Record<string, unknown> }) {
  return (
    <View style={{ gap: 6 }}>
      {Object.entries(data)
        .filter(([key]) => !HIDDEN_KEYS.has(key))
        .map(([key, value]) => {
          const label = key.replaceAll("_", " ");
          return (
            <View key={key} style={local.row}>
              <Text style={local.key}>{label.charAt(0).toUpperCase() + label.slice(1)}</Text>
              {key === "url" && typeof value === "string" && isHttpsUrl(value) ? (
                <Pressable accessibilityRole="link" accessibilityLabel={`Open ${value}`} onPress={() => void Linking.openURL(value).catch(() => undefined)} style={local.link}>
                  <Text style={local.value}>{value}</Text>
                  <ExternalLink color={colors.textMuted} size={12} />
                </Pressable>
              ) : (
                <Text style={local.value} selectable>
                  {show(value)}
                </Text>
              )}
            </View>
          );
        })}
    </View>
  );
}

interface GraphDetailSheetProps {
  node: GraphNode | null;
  edge: GraphEdge | null;
  edges: GraphEdge[];
  onClose: () => void;
}

/** What the selected node or relationship is, from the graph response itself (no extra request; the web's detail panel). */
export function GraphDetailSheet({ node, edge, edges, onClose }: GraphDetailSheetProps) {
  if (!node && !edge) return null;

  if (edge) {
    const correlation = edge.edge_type === "correlation";
    return (
      <Sheet visible title={correlation ? "Potential correlation" : "Stored relationship"} onClose={onClose}>
        <ScrollView style={{ maxHeight: 420 }} contentContainerStyle={{ gap: 10 }}>
          <Rows
            data={{
              type: edge.edge_type.replaceAll("_", " "),
              label: edge.label,
              ...(edge.strength !== null && { strength: edge.strength }),
              ...(edge.review_status && { status: edge.review_status }),
              from: edge.source,
              to: edge.target,
              ...edge.data,
            }}
          />
          {correlation && <Text style={local.notice}>{NOTICE}</Text>}
        </ScrollView>
        <Button label="Close details" variant="secondary" onPress={onClose} />
      </Sheet>
    );
  }

  const current = node as GraphNode;
  const touching = edges.filter((e) => e.source === current.id || e.target === current.id);
  const counts = {
    evidence: touching.filter((e) => e.edge_type === "evidence_of" && e.target === current.id).length,
    correlations: touching.filter((e) => e.edge_type === "correlation").length,
    ...(current.node_type === "face" && { similarity_results: touching.filter((e) => e.edge_type === "query").length }),
  };
  return (
    <Sheet visible title={`${NODE_TYPE_LABELS[current.node_type] ?? current.node_type}: ${current.label}`} onClose={onClose}>
      <ScrollView style={{ maxHeight: 420 }} contentContainerStyle={{ gap: 10 }}>
        {current.node_type === "correlation" && <Text style={local.notice}>{NOTICE}</Text>}
        <Rows data={current.data} />
        <View style={{ height: 1, backgroundColor: colors.border }} />
        <Rows data={counts} />
      </ScrollView>
      <Button label="Close details" variant="secondary" onPress={onClose} />
    </Sheet>
  );
}

const local = StyleSheet.create({
  row: { flexDirection: "row", gap: 10 },
  key: { color: colors.textFaint, fontSize: 12, width: 110 },
  value: { color: colors.text, fontSize: 13, flex: 1 },
  link: { flex: 1, flexDirection: "row", alignItems: "center", gap: 4 },
  notice: { ...StyleSheet.flatten(styles.muted), color: "#fde68a", fontWeight: "600" },
});
