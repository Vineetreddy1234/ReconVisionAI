import type { InvestigationGraph } from "../types/graph";
import type { TimelineEventType, TimelinePage, TimelineSync } from "../types/timeline";
import { API_PREFIX, request } from "./api";

const base = (investigationId: number) => `${API_PREFIX}/investigations/${investigationId}`;

export interface TimelineQuery {
  page: number;
  pageSize: number;
  eventTypes?: TimelineEventType[];
  from?: string;
}

/** The same calls as the web's graphApi. Graph and timeline are read-only projections built by the backend. */
export const graphApi = {
  /** All node types; filtering by type happens in the view (as on the web). */
  graph: (investigationId: number) => request<InvestigationGraph>(`${base(investigationId)}/graph`),
  /** Newest first; `event_type` repeated for several types; `from` is an ISO timestamp. */
  timeline: (investigationId: number, { page, pageSize, eventTypes = [], from }: TimelineQuery) => {
    const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
    for (const type of eventTypes) params.append("event_type", type);
    if (from) params.set("from", from);
    return request<TimelinePage>(`${base(investigationId)}/timeline?${params}`);
  },
  /** Backfill events for records created before the timeline existed (409 on closed investigations). */
  syncTimeline: (investigationId: number) => request<TimelineSync>(`${base(investigationId)}/timeline/sync`, { method: "POST" }),
};
