import type { GraphEdge } from "../../types/graph";

/** One place that decides how an edge looks; the legend renders the same styles. */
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

const ITEMS: Array<[string, { stroke: string; strokeWidth: number; strokeDasharray?: string }]> = [
  ["Observed relationship (stored link)", { stroke: "#71717a", strokeWidth: 1.25 }],
  ["Evidence reference", { stroke: "#52525b", strokeWidth: 1, strokeDasharray: "3 3" }],
  ["Stored correlation", { stroke: "#7dd3fc", strokeWidth: 3 }],
  ["Visual similarity", { stroke: "#c4b5fd", strokeWidth: 2.5, strokeDasharray: "2 3" }],
  ["Weak attribute relationship", { stroke: "#a1a1aa", strokeWidth: 1.8, strokeDasharray: "6 4" }],
];

export default function GraphLegend() {
  return (
    <div className="space-y-2 text-xs text-zinc-400">
      <ul className="flex flex-wrap gap-x-4 gap-y-1" aria-label="Edge legend">
        {ITEMS.map(([label, style]) => (
          <li key={label} className="flex items-center gap-2">
            <svg width="28" height="8" aria-hidden>
              <line x1="0" y1="4" x2="28" y2="4" {...style} />
            </svg>
            {label}
          </li>
        ))}
      </ul>
      <p className="text-zinc-500">
        Line width follows the stored strength. Dismissed correlations are faded and labelled. Correlation results are
        investigative leads and require human verification.
      </p>
    </div>
  );
}
