// Mirrors backend/app/schemas/graph.py, graph part (kept identical to frontend/src/types/graph.ts).

export type NodeType = "source" | "input" | "profile" | "image" | "face" | "similarity" | "evidence" | "correlation";
export type EdgeType =
  | "references"
  | "found_on"
  | "discovered_for"
  | "contains"
  | "query"
  | "candidate"
  | "evidence_of"
  | "correlates"
  | "correlation";

export const NODE_TYPES: NodeType[] = ["source", "input", "profile", "image", "face", "similarity", "evidence", "correlation"];

export const NODE_TYPE_LABELS: Record<NodeType, string> = {
  source: "Source",
  input: "Input",
  profile: "Profile",
  image: "Image",
  face: "Face",
  similarity: "Similarity",
  evidence: "Evidence",
  correlation: "Correlation",
};

export interface GraphNode {
  /** Stable "<node_type>:<database id>". */
  id: string;
  node_type: NodeType;
  label: string;
  data: Record<string, unknown>;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  edge_type: EdgeType;
  label: string | null;
  /** Stored correlation strength or similarity score, never a probability of identity. */
  strength: number | null;
  review_status: string | null;
  data: Record<string, unknown>;
}

export interface InvestigationGraph {
  investigation_id: number;
  nodes: GraphNode[];
  edges: GraphEdge[];
  node_count: number;
  edge_count: number;
  notice: string;
}
