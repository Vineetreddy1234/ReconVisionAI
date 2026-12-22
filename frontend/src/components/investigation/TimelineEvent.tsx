import {
  AtSign,
  CheckCheck,
  FileCheck,
  FolderPlus,
  Fingerprint,
  GitCompare,
  Globe,
  Image,
  Link2,
  ListChecks,
  ScanFace,
  Search,
  Share2,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";

import { ENTITY_NODE, type TimelineEvent as Event, type TimelineEventType } from "../../types/timeline";

const ICONS: Record<TimelineEventType, LucideIcon> = {
  INVESTIGATION_CREATED: FolderPlus,
  USERNAME_ADDED: AtSign,
  INPUT_PROCESSED: ListChecks,
  PROFILE_DISCOVERED: Globe,
  IMAGE_UPLOADED: Image,
  IMAGE_PROCESSED: Image,
  FACE_DETECTED: ScanFace,
  EMBEDDING_GENERATED: Fingerprint,
  SIMILARITY_SEARCHED: Search,
  SIMILARITY_RESULT_CREATED: GitCompare,
  EVIDENCE_CREATED: FileCheck,
  EVIDENCE_REVIEWED: CheckCheck,
  CORRELATION_CREATED: Link2,
  CORRELATION_REVIEWED: CheckCheck,
};

const timeFormat = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" });
const LONG = 140;

interface TimelineEventProps {
  event: Event;
  onShowInGraph: (nodeId: string) => void;
}

export default function TimelineEvent({ event, onShowInGraph }: TimelineEventProps) {
  const [expanded, setExpanded] = useState(false);
  const Icon = ICONS[event.event_type];
  const description = event.description ?? "";
  const long = description.length > LONG;
  const nodeId = event.entity_type && event.entity_id !== null ? `${ENTITY_NODE[event.entity_type]}:${event.entity_id}` : null;
  return (
    <li className="relative flex gap-3 pb-4 pl-1" aria-label={`${event.title} at ${timeFormat.format(new Date(event.occurred_at))}`}>
      <span className="relative z-10 grid size-7 shrink-0 place-items-center rounded-full border border-line bg-panel text-zinc-300">
        <Icon className="size-3.5" aria-hidden />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2">
          <time dateTime={event.occurred_at} className="text-xs tabular-nums text-zinc-500" title={new Date(event.occurred_at).toLocaleString()}>
            {timeFormat.format(new Date(event.occurred_at))}
          </time>
          <p className="text-sm font-medium text-zinc-100">{event.title}</p>
          {event.entity_type && <span className="text-[11px] uppercase tracking-wide text-zinc-500">{event.entity_type.replace("_", " ")}</span>}
        </div>
        {description && (
          <p className="mt-0.5 text-xs text-zinc-400">
            {long && !expanded ? `${description.slice(0, LONG)}…` : description}{" "}
            {long && (
              <button type="button" className="text-zinc-300 underline-offset-4 hover:underline" onClick={() => setExpanded(!expanded)} aria-expanded={expanded}>
                {expanded ? "Less" : "More"}
              </button>
            )}
          </p>
        )}
        {nodeId && (
          <button
            type="button"
            onClick={() => onShowInGraph(nodeId)}
            className="mt-1 inline-flex items-center gap-1 text-xs text-zinc-400 underline-offset-4 hover:text-zinc-200 hover:underline"
          >
            <Share2 className="size-3" aria-hidden />
            Show in graph
          </button>
        )}
      </div>
    </li>
  );
}
