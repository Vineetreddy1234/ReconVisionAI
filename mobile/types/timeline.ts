// Mirrors backend/app/schemas/graph.py, timeline part (kept identical to frontend/src/types/timeline.ts).
import type { NodeType } from "./graph";

export type TimelineEventType =
  | "INVESTIGATION_CREATED"
  | "USERNAME_ADDED"
  | "INPUT_PROCESSED"
  | "PROFILE_DISCOVERED"
  | "IMAGE_UPLOADED"
  | "IMAGE_PROCESSED"
  | "FACE_DETECTED"
  | "EMBEDDING_GENERATED"
  | "SIMILARITY_SEARCHED"
  | "SIMILARITY_RESULT_CREATED"
  | "EVIDENCE_CREATED"
  | "EVIDENCE_REVIEWED"
  | "CORRELATION_CREATED"
  | "CORRELATION_REVIEWED";

export type TimelineEntityType = "INPUT" | "PROFILE" | "IMAGE" | "FACE" | "SIMILARITY_RESULT" | "EVIDENCE" | "CORRELATION";

export interface TimelineEvent {
  id: number;
  event_type: TimelineEventType;
  title: string;
  description: string | null;
  occurred_at: string;
  entity_type: TimelineEntityType | null;
  entity_id: number | null;
  details: Record<string, unknown>;
}

export interface TimelinePage {
  items: TimelineEvent[];
  total: number;
  page: number;
  page_size: number;
}

export interface TimelineSync {
  investigation_id: number;
  created: number;
  existing: number;
  total: number;
}

/** UI filter categories -> event types (the backend filters by type). */
export const TIMELINE_CATEGORIES: Record<string, TimelineEventType[]> = {
  Discovery: ["USERNAME_ADDED", "INPUT_PROCESSED", "PROFILE_DISCOVERED"],
  Images: ["IMAGE_UPLOADED", "IMAGE_PROCESSED"],
  Vision: ["FACE_DETECTED", "EMBEDDING_GENERATED"],
  Similarity: ["SIMILARITY_SEARCHED", "SIMILARITY_RESULT_CREATED"],
  Evidence: ["EVIDENCE_CREATED"],
  Correlations: ["CORRELATION_CREATED"],
  Reviews: ["EVIDENCE_REVIEWED", "CORRELATION_REVIEWED"],
};

/** The graph node that shows an event's record. */
export const ENTITY_NODE: Record<TimelineEntityType, NodeType> = {
  INPUT: "input",
  PROFILE: "profile",
  IMAGE: "image",
  FACE: "face",
  SIMILARITY_RESULT: "similarity",
  EVIDENCE: "evidence",
  CORRELATION: "correlation",
};
