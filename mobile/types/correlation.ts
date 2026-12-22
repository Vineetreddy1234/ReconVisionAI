// Mirrors backend/app/schemas/correlation.py (kept identical to frontend/src/types/correlation.ts).

export type EvidenceType = "USERNAME" | "PROFILE" | "IMAGE" | "FACE" | "SIMILARITY_RESULT";
export type CorrelationType = "USERNAME_MATCH" | "VISUAL_SIMILARITY" | "SHARED_ATTRIBUTE" | "PROFILE_LINK";
/** ACCEPTED means "useful for this investigation", never "same person". */
export type ReviewStatus = "UNREVIEWED" | "ACCEPTED" | "DISMISSED";

export const EVIDENCE_TYPE_LABELS: Record<EvidenceType, string> = {
  USERNAME: "Searched username",
  PROFILE: "Public profile",
  IMAGE: "Image",
  FACE: "Detected face",
  SIMILARITY_RESULT: "Similarity result",
};

export const CORRELATION_TYPE_LABELS: Record<CorrelationType, string> = {
  USERNAME_MATCH: "Username match",
  VISUAL_SIMILARITY: "Visual similarity",
  SHARED_ATTRIBUTE: "Shared attribute",
  PROFILE_LINK: "Profile link",
};

export const REVIEW_LABELS: Record<ReviewStatus, string> = {
  UNREVIEWED: "Unreviewed",
  ACCEPTED: "Accepted",
  DISMISSED: "Dismissed",
};

export interface Evidence {
  id: number;
  investigation_id: number;
  evidence_type: EvidenceType;
  status: ReviewStatus;
  reviewed_at: string | null;
  subject: { type: "USERNAME_INPUT" | "PROFILE" | "IMAGE" | "FACE" | "SIMILARITY_RESULT"; id: number };
  title: string;
  description: string | null;
  url: string | null;
  sha256: string | null;
  source: { id: number; name: string } | null;
  /** Small provenance values (platform, file name, face index, score, model...). Shape depends on the type. */
  details: Record<string, unknown>;
  observed_at: string;
  created_at: string;
  updated_at: string;
}

export interface EvidenceList {
  items: Evidence[];
  total: number;
  limit: number;
  offset: number;
}

export interface EvidenceRef {
  id: number;
  evidence_type: EvidenceType;
  title: string;
  url: string | null;
  status: ReviewStatus;
}

export interface Correlation {
  id: number;
  investigation_id: number;
  correlation_type: CorrelationType;
  directed: boolean;
  evidence_a: EvidenceRef;
  evidence_b: EvidenceRef;
  /** Strength of the observed relationship (0..1), not a probability of identity. */
  strength: number;
  explanation: string;
  details: Record<string, unknown>;
  status: ReviewStatus;
  reviewed_at: string | null;
  notice: string;
  created_at: string;
  updated_at: string;
}

export interface CorrelationList {
  items: Correlation[];
  total: number;
  limit: number;
  offset: number;
}

export interface CorrelationRun {
  investigation_id: number;
  evidence_total: number;
  evidence_created: number;
  evidence_updated: number;
  evidence_removed: number;
  correlations_total: number;
  correlations_created: number;
  correlations_existing: number;
  correlations_updated: number;
  correlations_unchanged: number;
  correlations_removed: number;
  by_type: Record<CorrelationType, number>;
  similarity_threshold: number;
  duration_ms: number;
  notice: string;
}
