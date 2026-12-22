import { List, Maximize2, RefreshCw, Share2, ZoomIn, ZoomOut } from "lucide-react-native";
import { useEffect, useMemo, useRef, useState } from "react";
import { type LayoutChangeEvent, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import Svg, { Line, Polygon, Text as SvgText } from "react-native-svg";

import { useApiResource } from "../../hooks/useApiResource";
import { graphApi } from "../../services/graph";
import { NODE_TYPE_LABELS, NODE_TYPES, type GraphEdge, type GraphNode, type NodeType } from "../../types/graph";
import { colors } from "../../utils/theme";
import { Button, ErrorBox, LoadingState, Notice, Screen, Sheet, styles } from "../ui";
import { GraphDetailSheet } from "./GraphDetailSheet";
import { edgeLabel, edgeStyle, isDirected, LEGEND, layout, NODE_HEIGHT, NODE_ICONS, NODE_WIDTH, statusText } from "./graphModel";

const PAD = 24;
const MIN_ZOOM = 0.2;
const MAX_ZOOM = 1.5;

type Selection = { kind: "node"; id: string } | { kind: "edge"; id: string } | null;

interface InvestigationGraphProps {
  investigationId: number;
  /** A node to select and center (e.g. "Show in graph" from the timeline): the backend's node id. */
  focusNodeId: string | null;
}

/**
 * The web's "Investigation Graph": every node is a stored record and every line a stored relationship or correlation,
 * exactly as the backend returns them (nothing computed here). Mobile: scroll to pan, buttons to zoom/fit, tap a node,
 * or browse nodes and correlations in a list (the web's select box), with details in a bottom sheet.
 */
export function InvestigationGraph({ investigationId, focusNodeId }: InvestigationGraphProps) {
  const graph = useApiResource(() => graphApi.graph(investigationId), [investigationId]);
  const [hidden, setHidden] = useState<Set<NodeType>>(new Set());
  const [selection, setSelection] = useState<Selection>(null);
  const [browsing, setBrowsing] = useState(false);
  const [viewport, setViewport] = useState(0);
  const [zoom, setZoom] = useState<number | null>(null); // null = fit to width
  const horizontal = useRef<ScrollView>(null);
  const vertical = useRef<ScrollView>(null);

  const data = graph.data;
  const positions = useMemo(() => layout(data?.nodes ?? []), [data]);
  const visibleNodes = useMemo(() => (data?.nodes ?? []).filter((n) => !hidden.has(n.node_type)), [data, hidden]);
  const visibleIds = useMemo(() => new Set(visibleNodes.map((n) => n.id)), [visibleNodes]);
  const visibleEdges = useMemo(() => (data?.edges ?? []).filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target)), [data, visibleIds]);
  const counts = useMemo(
    () => Object.fromEntries(NODE_TYPES.map((t) => [t, (data?.nodes ?? []).filter((n) => n.node_type === t).length])) as Record<NodeType, number>,
    [data],
  );

  // Canvas bounds from the layout (computed once per response, not per interaction).
  const bounds = useMemo(() => {
    const all = [...positions.values()];
    const minX = Math.min(0, ...all.map((p) => p.x));
    const maxX = Math.max(0, ...all.map((p) => p.x));
    const maxY = Math.max(0, ...all.map((p) => p.y));
    return { minX, width: maxX - minX + NODE_WIDTH + PAD * 2, height: maxY + NODE_HEIGHT + PAD * 2 };
  }, [positions]);
  const at = (id: string) => {
    const p = positions.get(id) ?? { x: 0, y: 0 };
    return { left: p.x - bounds.minX + PAD, top: p.y + PAD };
  };
  const fit = viewport ? Math.min(1, Math.max(MIN_ZOOM, viewport / bounds.width)) : 1;
  const scale = zoom ?? fit;

  // "Show in graph": once per request, show the node's type, select it and zoom in (state adjusted during render, the
  // React pattern for reacting to new props/data), then scroll it into the middle (an effect: the scroll views).
  const [focused, setFocused] = useState<{ id: string; left: number; top: number; scale: number } | null>(null);
  const target = focusNodeId && data && focused?.id !== focusNodeId ? data.nodes.find((n) => n.id === focusNodeId) : undefined;
  if (target) {
    const nextScale = Math.max(scale, 0.8);
    setFocused({ id: target.id, ...at(target.id), scale: nextScale });
    setHidden((current) => {
      const next = new Set(current);
      next.delete(target.node_type);
      return next;
    });
    setSelection({ kind: "node", id: target.id });
    setZoom(nextScale);
  }
  useEffect(() => {
    if (!focused) return;
    const frame = requestAnimationFrame(() => {
      horizontal.current?.scrollTo({ x: Math.max(0, (focused.left + NODE_WIDTH / 2) * focused.scale - viewport / 2), animated: true });
      vertical.current?.scrollTo({ y: Math.max(0, focused.top * focused.scale - 120), animated: true });
    });
    return () => cancelAnimationFrame(frame);
    // Scroll once per focus request (not on every viewport change).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focused]);

  function toggle(type: NodeType) {
    const next = new Set(hidden);
    if (next.has(type)) next.delete(type);
    else next.add(type);
    setHidden(next);
  }

  const node = selection?.kind === "node" ? (data?.nodes.find((n) => n.id === selection.id) ?? null) : null;
  const edge = selection?.kind === "edge" ? (data?.edges.find((e) => e.id === selection.id) ?? null) : null;

  if (graph.error && !data) {
    return (
      <Screen>
        <ErrorBox title="Unable to load graph." message={graph.error.message} />
        <Button label="Retry" variant="secondary" onPress={() => void graph.reload()} />
      </Screen>
    );
  }
  if (!data) {
    return (
      <Screen>
        <LoadingState label="Loading investigation graph..." />
      </Screen>
    );
  }

  return (
    <ScrollView ref={vertical} contentContainerStyle={{ padding: 20, gap: 14 }}>
      <View style={local.header}>
        <View style={local.title}>
          <Share2 color={colors.textMuted} size={14} />
          <Text style={local.titleText} accessibilityRole="header">
            Investigation Graph
          </Text>
        </View>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Refresh"
          accessibilityState={{ disabled: graph.loading, busy: graph.loading }}
          disabled={graph.loading}
          onPress={() => void graph.reload()}
          style={[local.tool, graph.loading && styles.buttonDisabled]}
        >
          <RefreshCw color={colors.text} size={14} />
          <Text style={local.toolText}>Refresh</Text>
        </Pressable>
      </View>
      <Text style={styles.muted}>
        Every node is a record stored in this investigation and every line is a stored relationship or a Phase 8 correlation. Nothing is inferred. Graph
        relationships and similarity results are investigative leads; they do not establish identity and require human verification.
      </Text>
      {graph.error && <ErrorBox title="Unable to load graph." message={graph.error.message} />}

      {data.node_count === 0 ? (
        <Notice
          title="No graph data yet."
          message="Run discovery, upload images, process faces, or create evidence and correlations to populate the graph."
        />
      ) : (
        <>
          <View style={local.chips} accessibilityLabel="Graph node types">
            <Chip label="All" pressed={hidden.size === 0} onPress={() => setHidden(new Set())} />
            {NODE_TYPES.filter((type) => counts[type] > 0).map((type) => (
              <Chip key={type} label={`${NODE_TYPE_LABELS[type]} (${counts[type]})`} Icon={NODE_ICONS[type]} pressed={!hidden.has(type)} struck={hidden.has(type)} onPress={() => toggle(type)} />
            ))}
          </View>

          <View style={local.tools}>
            <ToolButton label="Zoom out" Icon={ZoomOut} onPress={() => setZoom(Math.max(MIN_ZOOM, scale / 1.25))} disabled={scale <= MIN_ZOOM} />
            <ToolButton label="Zoom in" Icon={ZoomIn} onPress={() => setZoom(Math.min(MAX_ZOOM, scale * 1.25))} disabled={scale >= MAX_ZOOM} />
            <ToolButton label="Fit" Icon={Maximize2} onPress={() => setZoom(null)} />
            <ToolButton label="Browse" Icon={List} onPress={() => setBrowsing(true)} accessibilityLabel="Select a node or correlation" />
          </View>

          <View style={local.canvas} onLayout={(event: LayoutChangeEvent) => setViewport(event.nativeEvent.layout.width)} accessibilityLabel="Investigation graph canvas">
            <ScrollView ref={horizontal} horizontal nestedScrollEnabled showsHorizontalScrollIndicator>
              <View style={{ width: bounds.width * scale, height: bounds.height * scale }}>
                <View testID="graph-canvas" style={{ width: bounds.width, height: bounds.height, transform: [{ scale }], transformOrigin: "top left" }}>
                  <Svg width={bounds.width} height={bounds.height} style={StyleSheet.absoluteFill}>
                    {visibleEdges.map((item) => (
                      <EdgeLine key={item.id} edge={item} from={at(item.source)} to={at(item.target)} selected={edge?.id === item.id} />
                    ))}
                  </Svg>
                  {visibleNodes.map((item) => (
                    <NodeBox key={item.id} node={item} position={at(item.id)} selected={node?.id === item.id} onPress={() => setSelection({ kind: "node", id: item.id })} />
                  ))}
                </View>
              </View>
            </ScrollView>
          </View>

          <Text style={styles.muted}>
            {data.node_count} nodes, {data.edge_count} relationships ({visibleNodes.length} and {visibleEdges.length} shown).
          </Text>
          <Legend />
        </>
      )}

      <Sheet visible={browsing} title="Select a node or correlation" onClose={() => setBrowsing(false)}>
        <ScrollView style={{ maxHeight: 420 }} contentContainerStyle={{ gap: 4 }}>
          <Text style={styles.heading}>NODES</Text>
          {visibleNodes.map((item) => (
            <BrowseRow
              key={item.id}
              label={`${item.node_type}: ${item.label}`}
              onPress={() => {
                setBrowsing(false);
                setSelection({ kind: "node", id: item.id });
              }}
            />
          ))}
          <Text style={[styles.heading, { marginTop: 8 }]}>CORRELATIONS</Text>
          {visibleEdges
            .filter((item) => item.edge_type === "correlation")
            .map((item) => (
              <BrowseRow
                key={item.id}
                label={item.label ?? item.id}
                onPress={() => {
                  setBrowsing(false);
                  setSelection({ kind: "edge", id: item.id });
                }}
              />
            ))}
        </ScrollView>
        <Button label="Cancel" variant="secondary" onPress={() => setBrowsing(false)} />
      </Sheet>
      <GraphDetailSheet node={node} edge={edge} edges={data.edges} onClose={() => setSelection(null)} />
    </ScrollView>
  );
}

function NodeBox({ node, position, selected, onPress }: { node: GraphNode; position: { left: number; top: number }; selected: boolean; onPress: () => void }) {
  const Icon = NODE_ICONS[node.node_type];
  const status = statusText(node);
  return (
    <Pressable
      testID={`graph-node-${node.id}`}
      accessibilityRole="button"
      accessibilityLabel={`${node.node_type} ${node.label}${status ? `, ${status}` : ""}`}
      accessibilityState={{ selected }}
      onPress={onPress}
      style={[local.node, position, selected && local.nodeSelected, node.data.status === "DISMISSED" && { opacity: 0.6 }]}
    >
      <View style={local.nodeType}>
        {Icon ? <Icon color={colors.textFaint} size={11} /> : null}
        <Text style={local.nodeTypeText}>{(NODE_TYPE_LABELS[node.node_type] ?? node.node_type).toUpperCase()}</Text>
        {selected && <Text style={[local.nodeTypeText, { marginLeft: "auto", color: colors.text }]}>SELECTED</Text>}
      </View>
      <Text style={local.nodeLabel} numberOfLines={1}>
        {node.label}
      </Text>
      {status ? (
        <Text style={local.nodeStatus} numberOfLines={1}>
          {status}
        </Text>
      ) : null}
    </Pressable>
  );
}

function EdgeLine({ edge, from, to, selected }: { edge: GraphEdge; from: { left: number; top: number }; to: { left: number; top: number }; selected: boolean }) {
  const style = edgeStyle(edge);
  // Bottom of the source node to the top of the target node (the web's handles).
  const x1 = from.left + NODE_WIDTH / 2;
  const y1 = from.top + NODE_HEIGHT;
  const x2 = to.left + NODE_WIDTH / 2;
  const y2 = to.top;
  const angle = Math.atan2(y2 - y1, x2 - x1);
  const head = (offset: number) => `${x2 - 9 * Math.cos(angle + offset)},${y2 - 9 * Math.sin(angle + offset)}`;
  const label = edgeLabel(edge);
  return (
    <>
      <Line x1={x1} y1={y1} x2={x2} y2={y2} stroke={selected ? colors.text : style.stroke} strokeWidth={style.strokeWidth} strokeDasharray={style.strokeDasharray} opacity={style.opacity ?? 1} />
      {isDirected(edge) && <Polygon points={`${x2},${y2} ${head(0.45)} ${head(-0.45)}`} fill={style.stroke} opacity={style.opacity ?? 1} />}
      {label ? (
        <SvgText x={(x1 + x2) / 2} y={(y1 + y2) / 2} fill="#d4d4d8" fontSize={10} textAnchor="middle">
          {label}
        </SvgText>
      ) : null}
    </>
  );
}

function Legend() {
  return (
    <View style={{ gap: 8 }} accessibilityLabel="Edge legend">
      {LEGEND.map(([label, style]) => (
        <View key={label} style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
          <Svg width={28} height={8}>
            <Line x1={0} y1={4} x2={28} y2={4} stroke={style.stroke} strokeWidth={style.strokeWidth} strokeDasharray={style.strokeDasharray} />
          </Svg>
          <Text style={styles.muted}>{label}</Text>
        </View>
      ))}
      <Text style={styles.muted}>
        Line width follows the stored strength. Dismissed correlations are faded and labelled. Correlation results are investigative leads and require
        human verification.
      </Text>
    </View>
  );
}

function Chip({ label, Icon, pressed, struck, onPress }: { label: string; Icon?: typeof ZoomIn; pressed: boolean; struck?: boolean; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: pressed }} accessibilityLabel={label} onPress={onPress} style={[local.chip, pressed && local.chipOn]}>
      {Icon && <Icon color={pressed ? colors.text : colors.textFaint} size={14} />}
      <Text style={[local.chipText, pressed && { color: colors.text }, struck && { textDecorationLine: "line-through" }]}>{label}</Text>
    </Pressable>
  );
}

function ToolButton({ label, Icon, onPress, disabled, accessibilityLabel }: { label: string; Icon: typeof ZoomIn; onPress: () => void; disabled?: boolean; accessibilityLabel?: string }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel ?? label}
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      style={[local.tool, disabled && styles.buttonDisabled]}
    >
      <Icon color={colors.text} size={14} />
      <Text style={local.toolText}>{label}</Text>
    </Pressable>
  );
}

function BrowseRow({ label, onPress }: { label: string; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} style={({ pressed }) => [local.browse, pressed && { backgroundColor: colors.surface }]}>
      <Text style={styles.body} numberOfLines={1}>
        {label}
      </Text>
    </Pressable>
  );
}

const local = StyleSheet.create({
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between" },
  title: { flexDirection: "row", alignItems: "center", gap: 6 },
  titleText: { color: colors.text, fontSize: 14, fontWeight: "600" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  chip: { flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: 10, paddingVertical: 7, borderWidth: 1, borderColor: colors.border, borderRadius: 6 },
  chipOn: { borderColor: colors.textFaint, backgroundColor: colors.surfaceStrong }, // the web: border-zinc-500 bg-surface-strong
  chipText: { color: colors.textFaint, fontSize: 12, fontWeight: "500" },
  tools: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  tool: { flexDirection: "row", alignItems: "center", gap: 6, minHeight: 40, paddingHorizontal: 12, borderWidth: 1, borderColor: colors.border, borderRadius: 8, backgroundColor: colors.surfaceStrong }, // the web secondary button
  toolText: { color: colors.text, fontSize: 12, fontWeight: "500" },
  canvas: { borderWidth: 1, borderColor: colors.border, borderRadius: 12, backgroundColor: colors.panel, overflow: "hidden", minHeight: 200 },
  node: {
    position: "absolute",
    width: NODE_WIDTH,
    height: NODE_HEIGHT,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 8,
    backgroundColor: colors.panel,
    paddingHorizontal: 10,
    paddingVertical: 6,
    gap: 1,
  },
  nodeSelected: { borderColor: colors.text, borderWidth: 2 },
  nodeType: { flexDirection: "row", alignItems: "center", gap: 4 },
  nodeTypeText: { color: colors.textFaint, fontSize: 9, letterSpacing: 0.6 },
  nodeLabel: { color: colors.text, fontSize: 12, fontWeight: "600" },
  nodeStatus: { color: colors.textMuted, fontSize: 10 },
  browse: { paddingVertical: 10, paddingHorizontal: 4, borderBottomWidth: 1, borderBottomColor: colors.border },
});
