import "@xyflow/react/dist/style.css";

import { Background, type Edge, MarkerType, ReactFlow, ReactFlowProvider, useReactFlow, Controls } from "@xyflow/react";
import { RefreshCw, Share2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { useApiResource } from "../../hooks/useApiResource";
import { graphApi } from "../../services/graph";
import { NODE_TYPES, type GraphEdge, type GraphNode as GraphNodeData, type NodeType } from "../../types/graph";
import Button from "../ui/Button";
import Card from "../ui/Card";
import ErrorState from "../ui/ErrorState";
import LoadingState from "../ui/LoadingState";
import Notice from "../ui/Notice";
import GraphControls from "./GraphControls";
import GraphDetailPanel from "./GraphDetailPanel";
import GraphLegend, { edgeStyle } from "./GraphLegend";
import GraphNode, { type FlowNode } from "./GraphNode";

const NODE_TYPES_MAP = { record: GraphNode };
const PER_ROW = 6;
const X_GAP = 230;
const Y_GAP = 95;

/** Deterministic layered layout: one band per node type (sources at the top, correlations at the bottom),
 * nodes in id order, wrapped every PER_ROW nodes. The same graph always gets the same positions. */
export function layout(nodes: GraphNodeData[]): Map<string, { x: number; y: number }> {
  const positions = new Map<string, { x: number; y: number }>();
  let y = 0;
  for (const type of NODE_TYPES) {
    const band = nodes.filter((node) => node.node_type === type);
    band.forEach((node, index) => {
      const row = Math.floor(index / PER_ROW);
      const inRow = Math.min(PER_ROW, band.length - row * PER_ROW);
      positions.set(node.id, { x: (index % PER_ROW - (inRow - 1) / 2) * X_GAP, y: y + row * Y_GAP });
    });
    if (band.length) y += Math.ceil(band.length / PER_ROW) * Y_GAP + 40;
  }
  return positions;
}

function toFlowEdge(edge: GraphEdge): Edge {
  const correlation = edge.edge_type === "correlation";
  const style = edgeStyle(edge);
  return {
    id: edge.id,
    source: edge.source,
    target: edge.target,
    style,
    label: correlation ? `${edge.label}${edge.review_status && edge.review_status !== "UNREVIEWED" ? ` · ${edge.review_status.toLowerCase()}` : ""}` : undefined,
    labelStyle: { fill: "#d4d4d8", fontSize: 10 },
    labelBgStyle: { fill: "#18181b" },
    markerEnd: correlation && !edge.data.directed ? undefined : { type: MarkerType.ArrowClosed, color: style.stroke, width: 14, height: 14 },
    ariaLabel: `${edge.edge_type.replaceAll("_", " ")} from ${edge.source} to ${edge.target}${edge.label ? `: ${edge.label}` : ""}`,
  };
}

interface InvestigationGraphProps {
  investigationId: number;
  /** Bumped when workspace data changes. */
  version: number;
  /** A node to select and center (e.g. from the timeline); `token` re-triggers the same node. */
  focus: { nodeId: string; token: number } | null;
}

function GraphView({ investigationId, version, focus }: InvestigationGraphProps) {
  const graph = useApiResource(() => graphApi.graph(investigationId), [investigationId, version]);
  const [hidden, setHidden] = useState<Set<NodeType>>(new Set());
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<string | null>(null);
  const flow = useReactFlow();

  const data = graph.data;
  const positions = useMemo(() => layout(data?.nodes ?? []), [data]);
  const visibleNodes = useMemo(() => (data?.nodes ?? []).filter((n) => !hidden.has(n.node_type)), [data, hidden]);
  const visibleIds = useMemo(() => new Set(visibleNodes.map((n) => n.id)), [visibleNodes]);
  const visibleEdges = useMemo(
    () => (data?.edges ?? []).filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target)),
    [data, visibleIds],
  );
  const counts = useMemo(
    () => Object.fromEntries(NODE_TYPES.map((t) => [t, (data?.nodes ?? []).filter((n) => n.node_type === t).length])) as Record<NodeType, number>,
    [data],
  );

  // React Flow objects are built once per response; filtering and selection reuse them, and only the
  // selected item gets a new object, so large graphs are not re-processed on every interaction.
  const baseNodes = useMemo(
    () =>
      new Map(
        (data?.nodes ?? []).map((node): [string, FlowNode] => [
          node.id,
          { id: node.id, type: "record", position: positions.get(node.id) ?? { x: 0, y: 0 }, data: { node }, ariaLabel: `${node.node_type} ${node.label}` },
        ]),
      ),
    [data, positions],
  );
  const baseEdges = useMemo(() => new Map((data?.edges ?? []).map((edge): [string, Edge] => [edge.id, toFlowEdge(edge)])), [data]);
  const flowNodes = useMemo(
    () => visibleNodes.map((n) => baseNodes.get(n.id) as FlowNode).map((n) => (n.id === selectedNode ? { ...n, selected: true } : n)),
    [visibleNodes, baseNodes, selectedNode],
  );
  const flowEdges = useMemo(
    () => visibleEdges.map((e) => baseEdges.get(e.id) as Edge).map((e) => (e.id === selectedEdge ? { ...e, selected: true } : e)),
    [visibleEdges, baseEdges, selectedEdge],
  );

  // New data (after discovery, uploads, processing...) changes the layout: fit it again once rendered.
  // (Skipped while a focus request targets a node of this graph: centering on it wins.)
  useEffect(() => {
    if (!data?.node_count || (focus && data.nodes.some((n) => n.id === focus.nodeId))) return;
    const frame = requestAnimationFrame(() => void flow.fitView({ duration: 200 }));
    return () => cancelAnimationFrame(frame);
  }, [data, flow, focus]);

  // Focus requests (from the timeline): show the node's type, select it and center on it.
  useEffect(() => {
    if (!focus || !data) return;
    const target = data.nodes.find((n) => n.id === focus.nodeId);
    if (!target) return;
    setHidden((current) => {
      const next = new Set(current);
      next.delete(target.node_type);
      return next;
    });
    setSelectedEdge(null);
    setSelectedNode(target.id);
    const position = positions.get(target.id);
    if (position) void flow.setCenter(position.x + 100, position.y + 30, { zoom: 1.1, duration: 300 });
  }, [focus, data, positions, flow]);

  const node = data?.nodes.find((n) => n.id === selectedNode) ?? null;
  const edge = data?.edges.find((e) => e.id === selectedEdge) ?? null;

  return (
    <Card
      id="investigation-graph"
      title="Investigation Graph"
      icon={<Share2 className="size-3.5" aria-hidden />}
      actions={
        <Button variant="secondary" className="h-8 text-xs" onClick={() => void graph.reload()} disabled={graph.loading}>
          <RefreshCw className="size-3.5" aria-hidden />
          Refresh
        </Button>
      }
    >
      <div className="space-y-4">
        <p className="text-xs text-zinc-500">
          Every node is a record stored in this investigation and every line is a stored relationship or a Phase 8
          correlation. Nothing is inferred. Graph relationships and similarity results are investigative leads; they do
          not establish identity and require human verification.
        </p>
        {graph.error ? (
          <ErrorState
            title="Unable to load graph."
            message={graph.error.message}
            action={
              <Button variant="secondary" onClick={() => void graph.reload()}>
                Retry
              </Button>
            }
          />
        ) : !data ? (
          <LoadingState message="Loading investigation graph..." />
        ) : data.node_count === 0 ? (
          <Notice tone="info" title="No graph data yet.">
            Run discovery, upload images, process faces, or create evidence and correlations to populate the graph.
          </Notice>
        ) : (
          <>
            <GraphControls hidden={hidden} counts={counts} onChange={setHidden} />
            <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_280px]">
              <div className="h-[560px] overflow-hidden rounded-lg border border-line bg-panel" aria-label="Investigation graph canvas">
                <ReactFlow
                  nodes={flowNodes}
                  edges={flowEdges}
                  nodeTypes={NODE_TYPES_MAP}
                  colorMode="dark"
                  fitView
                  minZoom={0.05}
                  onlyRenderVisibleElements
                  nodesDraggable={false}
                  nodesConnectable={false}
                  onNodeClick={(_, n) => {
                    setSelectedEdge(null);
                    setSelectedNode(n.id);
                  }}
                  onEdgeClick={(_, e) => {
                    setSelectedNode(null);
                    setSelectedEdge(e.id);
                  }}
                  onPaneClick={() => {
                    setSelectedNode(null);
                    setSelectedEdge(null);
                  }}
                  proOptions={{ hideAttribution: false }}
                >
                  <Background gap={20} size={1} color="#27272a" />
                  <Controls showInteractive={false} />
                </ReactFlow>
              </div>
              <aside className="space-y-3 rounded-lg border border-line bg-panel p-3">
                <label className="block text-xs text-zinc-400">
                  Select a node or correlation
                  {/* Keyboard path to everything a click on the canvas can select. */}
                  <select
                    aria-label="Select a node"
                    value={selectedEdge ? `edge|${selectedEdge}` : (selectedNode ?? "")}
                    onChange={(event) => {
                      const value = event.target.value;
                      setSelectedEdge(value.startsWith("edge|") ? value.slice(5) : null);
                      setSelectedNode(value && !value.startsWith("edge|") ? value : null);
                    }}
                    className="mt-1 h-8 w-full rounded-lg border border-line bg-surface px-2 text-xs text-zinc-200"
                  >
                    <option value="">None</option>
                    <optgroup label="Nodes">
                      {visibleNodes.map((n) => (
                        <option key={n.id} value={n.id}>
                          {n.node_type}: {n.label}
                        </option>
                      ))}
                    </optgroup>
                    <optgroup label="Correlations">
                      {visibleEdges
                        .filter((e) => e.edge_type === "correlation")
                        .map((e) => (
                          <option key={e.id} value={`edge|${e.id}`}>
                            {e.label}
                          </option>
                        ))}
                    </optgroup>
                  </select>
                </label>
                <GraphDetailPanel
                  node={node}
                  edge={edge}
                  edges={data.edges}
                  onClose={() => {
                    setSelectedNode(null);
                    setSelectedEdge(null);
                  }}
                />
              </aside>
            </div>
            <p className="text-xs text-zinc-500">
              {data.node_count} nodes, {data.edge_count} relationships ({visibleNodes.length} and {visibleEdges.length} shown).
            </p>
            <GraphLegend />
          </>
        )}
      </div>
    </Card>
  );
}

/** The "Investigation Graph" section (React Flow: zoom, pan, fit view, node and edge selection). */
export default function InvestigationGraph(props: InvestigationGraphProps) {
  return (
    <ReactFlowProvider>
      <GraphView {...props} />
    </ReactFlowProvider>
  );
}
