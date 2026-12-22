import type { FailureReason } from "./osint";

export type PlatformStatusKind = "FOUND" | "NOT_FOUND" | "UNAVAILABLE" | "NOT_SUPPORTED";

export interface PlatformCatalogItem {
  key: string;
  platform: string;
  source_type: string;
  discovery_mode: string;
  configured: boolean;
  enabled_in_investigations: boolean;
  setup_hint: string | null;
}

export interface PlatformCatalogResponse {
  items: PlatformCatalogItem[];
  total: number;
}

export interface PlatformSearchStatus {
  connector: string;
  platform: string;
  source_type: string;
  discovery_mode: string;
  status: PlatformStatusKind;
  failure_reason: FailureReason | null;
  message: string;
  duration_ms: number;
  profile_count: number;
  direct_url?: string | null;
}

export interface UniversalProfileResult {
  platform: string;
  connector: string;
  username: string;
  display_name: string | null;
  profile_url: string;
  bio: string | null;
  location: string | null;
  website_url: string | null;
  avatar_url: string | null;
  discovery_method: string;
  match_type: "EXACT" | "SIMILAR";
  public_metadata: Record<string, unknown>;
}

export interface UniversalSearchResponse {
  username: string;
  searched_at: string;
  total_platforms: number;
  found_count: number;
  not_found_count: number;
  unavailable_count: number;
  not_supported_count: number;
  duplicates_removed: number;
  platform_statuses: PlatformSearchStatus[];
  profiles: UniversalProfileResult[];
}
