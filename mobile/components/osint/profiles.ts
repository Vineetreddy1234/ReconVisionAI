import type { ProfileSummary } from "../../types/osint";

/** Only a plain https URL may be opened in the browser (no javascript:, intent:, file:, http:, embedded spaces...). */
export function isHttpsUrl(value: string | null | undefined): value is string {
  return !!value && /^https:\/\/[^\s/?#<>"'`\\]+(\/[^\s<>"'`\\]*)?$/i.test(value);
}

export const MATCH_TYPE_LABELS = { EXACT: "Exact username", SIMILAR: "Similar username" } as const;

// The web's ProfileResultList: the exact username first, then similar ones, keeping the server's order within each.
// (Profile-matching results keep the backend's order unchanged, as on the web.)
const rank = (profile: Pick<ProfileSummary, "match_type">) => (profile.match_type === "EXACT" ? 0 : 1);

export function orderProfiles<T extends Pick<ProfileSummary, "match_type">>(profiles: T[]): T[] {
  return [...profiles].sort((a, b) => rank(a) - rank(b));
}
