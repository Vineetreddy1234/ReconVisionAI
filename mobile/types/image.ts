// Mirrors backend/app/schemas/image.py (kept identical to frontend/src/types/image.ts).

export type ImageStatus = "PENDING" | "PROCESSING" | "READY" | "FAILED";

export interface InvestigationImage {
  id: number;
  file_name: string;
  mime_type: string;
  file_size: number;
  width: number | null;
  height: number | null;
  sha256: string;
  source_type: string;
  status: ImageStatus;
  processing_error: string | null;
  face_count: number;
  created_at: string;
  processed_at: string | null;
}

export interface ImageList {
  items: InvestigationImage[];
  total: number;
  limit: number;
  offset: number;
}

/** A detected face-like region in original-image pixels (x = left, y = top). Not an identity. */
export interface DetectedFace {
  id: number;
  face_index: number;
  x: number;
  y: number;
  width: number;
  height: number;
  /** Technical image-quality heuristic, 0-1. Not identity confidence. */
  quality_score: number | null;
}
