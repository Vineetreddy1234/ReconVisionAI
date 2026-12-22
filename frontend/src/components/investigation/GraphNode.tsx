import { Handle, type Node, type NodeProps, Position } from "@xyflow/react";
import { AtSign, Database, FileCheck, GitCompare, Globe, Image, Link2, ScanFace, type LucideIcon } from "lucide-react";

import { NODE_TYPE_LABELS, type GraphNode as GraphNodeData, type NodeType } from "../../types/graph";
import { cn } from "../../utils/cn";

export const NODE_ICONS: Record<NodeType, LucideIcon> = {
  source: Database,
  input: AtSign,
  profile: Globe,
  image: Image,
  face: ScanFace,
  similarity: GitCompare,
  evidence: FileCheck,
  correlation: Link2,
};

export type FlowNode = Node<{ node: GraphNodeData }, "record">;

/** Status shown as text (never by colour alone). */
function statusText(node: GraphNodeData): string | null {
  const d = node.data;
  if (node.node_type === "correlation") return `${String(d.status).toLowerCase()}${d.weak ? " · weak" : ""}`;
  if (node.node_type === "evidence") return String(d.status).toLowerCase();
  if (node.node_type === "image") return `${String(d.status).toLowerCase()} · ${String(d.face_count)} faces`;
  if (node.node_type === "input") return String(d.status).toLowerCase();
  if (node.node_type === "face" && typeof d.quality_score === "number") return `quality ${d.quality_score.toFixed(2)}`;
  return null;
}

export default function GraphNode({ data, selected }: NodeProps<FlowNode>) {
  const node = data.node;
  const Icon = NODE_ICONS[node.node_type];
  const status = statusText(node);
  const dismissed = node.data.status === "DISMISSED";
  return (
    <div
      className={cn(
        "w-[200px] rounded-lg border bg-panel px-3 py-2 text-left shadow-sm",
        selected ? "border-zinc-200 ring-2 ring-zinc-300/40" : "border-line",
        dismissed && "opacity-60",
      )}
    >
      <Handle type="target" position={Position.Top} className="!size-1.5 !border-0 !bg-zinc-500" />
      <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wide text-zinc-500">
        <Icon className="size-3" aria-hidden />
        {NODE_TYPE_LABELS[node.node_type]}
        {selected && <span className="ml-auto text-zinc-300">selected</span>}
      </div>
      <p className="mt-0.5 truncate text-xs font-medium text-zinc-100" title={node.label}>
        {node.label}
      </p>
      {status && <p className="truncate text-[10px] text-zinc-400">{status}</p>}
      <Handle type="source" position={Position.Bottom} className="!size-1.5 !border-0 !bg-zinc-500" />
    </div>
  );
}
