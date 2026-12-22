import { AtSign, Database, FileCheck, GitCompare, Globe, ImageIcon, Link2, ScanFace } from "lucide-react-native";

import { NODE_TYPES, type GraphEdge, type GraphNode, type NodeType } from "../../types/graph";

export const NODE_ICONS: Record<NodeType, typeof Database> = {
  source: Database,
  input: AtSign,
  profile: Globe,
  image: ImageIcon,
  face: ScanFace,
  similarity: GitCompare,
  evidence: FileCheck,
  correlation: Link2,
};

export const NODE_WIDTH = 200;
export const NODE_HEIGHT = 62;
const PER_ROW = 6;
const X_GAP = 230;
const Y_GAP = 95;

/**
 * The web's deterministic layered layout (InvestigationGraph.layout): one band per node type (sources at the top,
 * correlations at the bottom), nodes in the backend's order, wrapped every 6. The same graph gets the same positions.
 * Positions are top-left corners; nothing about the records is inferred from them.
 */
export function layout(nodes: GraphNode[]): Map<string, { x: number; y: number }> {
  const positions = new Map<string, { x: number; y: number }>();
  let y = 0;
  for (const type of NODE_TYPES) {
    const band = nodes.filter((node) => node.node_type === type);
    band.forEach((node, index) => {
      const row = Math.floor(index / PER_ROW);
      const inRow = Math.min(PER_ROW, band.length - row * PER_ROW);
      positions.set(node.id, { x: ((index % PER_ROW) - (inRow - 1) / 2) * X_GAP, y: y + row * Y_GAP });
    });
    if (band.length) y += Math.ceil(band.length / PER_ROW) * Y_GAP + 40;
  }
  return positions;
}

/** The web's edgeStyle: one place decides how an edge looks; the legend shows the same styles. */
export function edgeStyle(edge: GraphEdge): { stroke: string; strokeWidth: number; strokeDasharray?: string; opacity?: number } {
  const dismissed = edge.review_status === "DISMISSED" ? { opacity: 0.35 } : {};
  if (edge.edge_type === "correlation") {
    // Width follows the stored strength, so a weak signal never looks stronger than a strong one.
    const strokeWidth = 1 + 2 * (edge.strength ?? 0);
    if (edge.data.weak) return { stroke: "#a1a1aa", strokeWidth, strokeDasharray: "6 4", ...dismissed };
    if (edge.data.correlation_type === "VISUAL_SIMILARITY") return { stroke: "#c4b5fd", strokeWidth, strokeDasharray: "2 3", ...dismissed };
    return { stroke: "#7dd3fc", strokeWidth, ...dismissed };
  }
  if (edge.edge_type === "evidence_of" || edge.edge_type === "correlates") return { stroke: "#52525b", strokeWidth: 1, strokeDasharray: "3 3" };
  return { stroke: "#71717a", strokeWidth: 1.25 };
}

export const LEGEND: [string, { stroke: string; strokeWidth: number; strokeDasharray?: string }][] = [
  ["Observed relationship (stored link)", { stroke: "#71717a", strokeWidth: 1.25 }],
  ["Evidence reference", { stroke: "#52525b", strokeWidth: 1, strokeDasharray: "3 3" }],
  ["Stored correlation", { stroke: "#7dd3fc", strokeWidth: 3 }],
  ["Visual similarity", { stroke: "#c4b5fd", strokeWidth: 2.5, strokeDasharray: "2 3" }],
  ["Weak attribute relationship", { stroke: "#a1a1aa", strokeWidth: 1.8, strokeDasharray: "6 4" }],
];

/** The web's edge label: correlation edges carry their label (and a non-default review status). */
export function edgeLabel(edge: GraphEdge): string | null {
  if (edge.edge_type !== "correlation") return null;
  return `${edge.label ?? ""}${edge.review_status && edge.review_status !== "UNREVIEWED" ? ` · ${edge.review_status.toLowerCase()}` : ""}`;
}

/** An arrowhead unless it's an undirected correlation (as on the web). */
export const isDirected = (edge: GraphEdge) => edge.edge_type !== "correlation" || !!edge.data.directed;

/** The web's node status line (text, never colour alone). */
export function statusText(node: GraphNode): string | null {
  const d = node.data;
  if (node.node_type === "correlation") return `${String(d.status).toLowerCase()}${d.weak ? " · weak" : ""}`;
  if (node.node_type === "evidence") return String(d.status).toLowerCase();
  if (node.node_type === "image") return `${String(d.status).toLowerCase()} · ${String(d.face_count)} faces`;
  if (node.node_type === "input") return String(d.status).toLowerCase();
  if (node.node_type === "face" && typeof d.quality_score === "number") return `quality ${d.quality_score.toFixed(2)}`;
  return null;
}
