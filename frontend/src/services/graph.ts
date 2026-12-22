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

export const graphApi = {
  /** Read-only projection of the investigation's stored records; filtering by type happens in the view. */
  graph: (investigationId: number) => request<InvestigationGraph>(`${base(investigationId)}/graph`),
  timeline: (investigationId: number, { page, pageSize, eventTypes = [], from }: TimelineQuery) => {
    const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
    for (const type of eventTypes) params.append("event_type", type);
    if (from) params.set("from", from);
    return request<TimelinePage>(`${base(investigationId)}/timeline?${params}`);
  },
  syncTimeline: (investigationId: number) =>
    request<TimelineSync>(`${base(investigationId)}/timeline/sync`, { method: "POST" }),
};
