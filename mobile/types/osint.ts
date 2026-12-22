// Mirrors backend/app/schemas/osint.py (kept identical to frontend/src/types/osint.ts).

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

/** One source's latest answer for one username. FAILED says nothing about whether a profile exists. */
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

/** POST /discover. */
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

/** GET /discovery. */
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
  /** EXACT: the login is the searched username; SIMILAR: a login containing it. Decided by the backend. */
  match_type: "EXACT" | "SIMILAR" | null;
}

export interface ProfileList {
  items: DiscoveredProfile[];
  total: number;
  limit: number;
  offset: number;
}

/** What every profile view shows. A discovered profile has all of it; a compared one lacks source/discovery times. */
export type ProfileSummary = Pick<
  DiscoveredProfile,
  "platform" | "username" | "display_name" | "profile_url" | "bio" | "location" | "website_url" | "avatar_url" | "searched_username" | "match_type"
> &
  Partial<Pick<DiscoveredProfile, "source" | "discovered_at" | "last_seen_at">>;

/** The backend's visual-comparison outcome. NOT_COMPARED: the profile has no usable photo (none, or found before matching existed). */
export type MatchResult = "MATCH" | "NO_MATCH" | "NOT_COMPARED";

/** POST /profile-matches: a discovered profile and how it compared with one uploaded image. */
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
  result: MatchResult;
  /** Why it matched: the same picture, or a similar face. */
  reason: "SAME_PICTURE" | "FACE" | null;
  /** Best face similarity when faces were compared. Not shown (the web doesn't), and never a decision input here. */
  score: number | null;
}

/** POST /profile-matches: every uploaded image compared with every discovered profile's photo. Nothing is stored. */
export interface ProfileMatchRun {
  images: { image_id: number; file_name: string; profiles: ComparedProfile[] }[];
  profiles_compared: number;
  profiles_not_checked: number;
}
