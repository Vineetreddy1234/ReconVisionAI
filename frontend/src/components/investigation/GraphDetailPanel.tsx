import { ExternalLink, X } from "lucide-react";

import { NODE_TYPE_LABELS, type GraphEdge, type GraphNode } from "../../types/graph";
import Button from "../ui/Button";
import { isHttpsUrl } from "./EvidenceCard";
import { NODE_ICONS } from "./GraphNode";

const HIDDEN_KEYS = new Set(["notice", "weak", "directed"]);
const NOTICE = "Potential correlation · Requires human verification";

function show(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : value.toFixed(2);
  if (Array.isArray(value)) return value.join(", ");
  return String(value);
}

function Rows({ data }: { data: Record<string, unknown> }) {
  return (
    <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 text-xs">
      {Object.entries(data)
        .filter(([key]) => !HIDDEN_KEYS.has(key))
        .map(([key, value]) => (
          <div key={key} className="contents">
            <dt className="capitalize text-zinc-500">{key.replaceAll("_", " ")}</dt>
            <dd className="break-words text-zinc-200">
              {key === "url" && typeof value === "string" && isHttpsUrl(value) ? (
                <a href={value} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 break-all underline-offset-4 hover:underline">
                  {value}
                  <ExternalLink className="size-3 shrink-0" aria-hidden />
                </a>
              ) : (
                show(value)
              )}
            </dd>
          </div>
        ))}
    </dl>
  );
}

interface GraphDetailPanelProps {
  node: GraphNode | null;
  edge: GraphEdge | null;
  edges: GraphEdge[];
  onClose: () => void;
}

/** What the selected node or edge is, from the graph response itself (no extra requests). */
export default function GraphDetailPanel({ node, edge, edges, onClose }: GraphDetailPanelProps) {
  if (!node && !edge) {
    return <p className="text-xs text-zinc-500">Select a node or a relationship to see its details.</p>;
  }
  const close = (
    <Button variant="ghost" className="h-7 px-2" onClick={onClose} aria-label="Close details">
      <X className="size-3.5" aria-hidden />
    </Button>
  );

  if (edge) {
    const correlation = edge.edge_type === "correlation";
    return (
      <section aria-label="Relationship details" className="space-y-2">
        <header className="flex items-center justify-between">
          <h3 className="text-sm font-medium text-zinc-100">{correlation ? "Potential correlation" : "Stored relationship"}</h3>
          {close}
        </header>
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
        {correlation && <p className="text-xs font-medium text-amber-200/90">{NOTICE}</p>}
      </section>
    );
  }

  const current = node as GraphNode;
  const Icon = NODE_ICONS[current.node_type];
  const touching = edges.filter((e) => e.source === current.id || e.target === current.id);
  const counts = {
    evidence: touching.filter((e) => e.edge_type === "evidence_of" && e.target === current.id).length,
    correlations: touching.filter((e) => e.edge_type === "correlation").length,
    ...(current.node_type === "face" && { similarity_results: touching.filter((e) => e.edge_type === "query").length }),
  };
  return (
    <section aria-label="Node details" className="space-y-2">
      <header className="flex items-center justify-between">
        <h3 className="flex min-w-0 items-center gap-2 text-sm font-medium text-zinc-100">
          <Icon className="size-4 shrink-0 text-zinc-400" aria-hidden />
          <span className="truncate">{NODE_TYPE_LABELS[current.node_type]}: {current.label}</span>
        </h3>
        {close}
      </header>
      {current.node_type === "correlation" && <p className="text-xs font-medium text-amber-200/90">{NOTICE}</p>}
      <Rows data={current.data} />
      <Rows data={counts} />
    </section>
  );
}
