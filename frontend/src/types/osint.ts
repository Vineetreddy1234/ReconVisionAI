// Mirrors backend/app/schemas/osint.py.

export type CheckOutcome = "FOUND" | "NOT_FOUND" | "FAILED";
export type FailureReason =
  | "TIMEOUT"
  | "NETWORK_ERROR"
  | "RATE_LIMITED"
  | "ACCESS_DENIED"
  | "SERVER_ERROR"
  | "UNEXPECTED_STATUS"
  | "INVALID_RESPONSE"
  | "RESPONSE_TOO_LARGE"
  | "BLOCKED_DESTINATION"
  | "UNSUPPORTED_USERNAME"
  | "INTERNAL_ERROR";

export interface CheckResult {
  input_id: number;
  username: string;
  connector: string;
  platform: string;
  outcome: CheckOutcome;
  failure_reason: FailureReason | null;
  duration_ms: number;
  checked_at: string | null;
}

export interface ConnectorSummary {
  connector: string;
  platform: string;
  found: number;
  not_found: number;
  failed: number;
}

export interface DiscoveryRun {
  investigation_id: number;
  investigation_status: string;
  status: "COMPLETED" | "PARTIAL" | "FAILED";
  usernames_processed: number;
  connectors_run: number;
  checks_run: number;
  found: number;
  not_found: number;
  failed: number;
  new_profiles: number;
  updated_profiles: number;
  results: CheckResult[];
}

/** A source that can be chosen for a discovery run; `configured: false` means it needs setup first. */
export interface SourceOption {
  key: string;
  platform: string;
  configured: boolean;
  setup_hint: string | null;
}

export interface DiscoveryStatus {
  investigation_id: number;
  investigation_status: string;
  status: "NOT_RUN" | "RUNNING" | "COMPLETED" | "PARTIAL" | "FAILED";
  username_inputs: number;
  searched_inputs: number;
  profiles_found: number;
  found: number;
  not_found: number;
  failed: number;
  last_discovered_at: string | null;
  connectors: ConnectorSummary[];
  checks: CheckResult[];
  sources: SourceOption[];
}

/** A potential public profile (username match), not a confirmed identity. */
export interface DiscoveredProfile {
  id: number;
  platform: string;
  connector: string | null;
  source: { id: number; name: string };
  username: string;
  display_name: string | null;
  profile_url: string;
  bio: string | null;
  location: string | null;
  website_url: string | null;
  avatar_url: string | null;
  discovery_method: string | null;
  searched_username: string | null;
  input_id: number | null;
  discovered_at: string;
  last_seen_at: string | null;
  /** EXACT: the login is the searched username; SIMILAR: a login containing it. */
  match_type: "EXACT" | "SIMILAR" | null;
}

export interface ProfileList {
  items: DiscoveredProfile[];
  total: number;
  limit: number;
  offset: number;
}

/** POST /profile-matches: every discovered profile compared with each uploaded image. */
export interface ComparedProfile {
  profile_id: number;
  platform: string;
  username: string;
  display_name: string | null;
  profile_url: string;
  avatar_url: string | null;
  bio: string | null;
  location: string | null;
  website_url: string | null;
  searched_username: string | null;
  match_type: "EXACT" | "SIMILAR" | null;
  /** NOT_COMPARED: the profile has no usable photo. */
  result: "MATCH" | "NO_MATCH" | "NOT_COMPARED";
  /** Why it matched: the same picture, or a similar face. */
  reason: "SAME_PICTURE" | "FACE" | null;
  score: number | null;
}

export interface ProfileMatchRun {
  images: { image_id: number; file_name: string; profiles: ComparedProfile[] }[];
  profiles_compared: number;
  profiles_not_checked: number;
}
