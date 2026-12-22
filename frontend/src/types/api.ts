export interface HealthResponse {
  status: "healthy" | "unhealthy";
  database: "connected" | "unavailable";
  schema: "loaded" | "not_migrated" | "unknown";
}

export type BackendStatus = "checking" | "connected" | "unavailable";

/** FastAPI error body: a message, or a list of validation errors (422). */
export interface ApiErrorBody {
  detail?: string | Array<{ loc: Array<string | number>; msg: string; type: string }>;
}
