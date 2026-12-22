import type { DiscoveryRun, DiscoveryStatus, ProfileList, ProfileMatchRun } from "../types/osint";
import { API_PREFIX, request } from "./api";

const base = (investigationId: number) => `${API_PREFIX}/investigations/${investigationId}`;
// Discovery contacts external sites one request at a time per source; allow it time to finish (as the web does).
const DISCOVERY_TIMEOUT_MS = 180_000;

/** The backend chooses every destination and talks to the sources; the app only names the investigation. */
export const osintApi = {
  /** `connectors`: source keys from the discovery status; every set-up source when omitted. */
  discover: (investigationId: number, connectors?: string[]) =>
    request<DiscoveryRun>(`${base(investigationId)}/discover`, {
      method: "POST",
      body: connectors ? { connectors } : undefined,
      timeoutMs: DISCOVERY_TIMEOUT_MS,
    }),
  status: (investigationId: number) => request<DiscoveryStatus>(`${base(investigationId)}/discovery`),
  profiles: (investigationId: number) => request<ProfileList>(`${base(investigationId)}/profiles?limit=100`),
  /** Compare every uploaded image with every discovered profile's photo (the backend does all of it; read-only). */
  matchProfiles: (investigationId: number) =>
    request<ProfileMatchRun>(`${base(investigationId)}/profile-matches`, { method: "POST", timeoutMs: 60_000 }),
};
