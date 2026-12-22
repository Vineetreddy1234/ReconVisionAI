import { ChevronLeft, ChevronRight, History, LoaderCircle, RefreshCw } from "lucide-react";
import { useState } from "react";

import { useApiResource } from "../../hooks/useApiResource";
import { graphApi } from "../../services/graph";
import type { InvestigationStatus } from "../../types/investigation";
import { TIMELINE_CATEGORIES, type TimelineEvent as Event, type TimelineSync } from "../../types/timeline";
import { errorText } from "../../utils/format";
import Button from "../ui/Button";
import Card from "../ui/Card";
import ErrorState from "../ui/ErrorState";
import LoadingState from "../ui/LoadingState";
import Notice from "../ui/Notice";
import TimelineEvent from "./TimelineEvent";
import TimelineFilters, { type DateRange, rangeStart } from "./TimelineFilters";

const PAGE_SIZE = 20;
const dayFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });

function dayLabel(iso: string, now = new Date()): string {
  const day = new Date(iso);
  const today = new Date(now);
  today.setHours(0, 0, 0, 0);
  const start = new Date(day);
  start.setHours(0, 0, 0, 0);
  const diff = Math.round((today.getTime() - start.getTime()) / 86400_000);
  return diff === 0 ? "Today" : diff === 1 ? "Yesterday" : dayFormat.format(day);
}

/** Consecutive events grouped under a day header (events arrive newest first). */
function groupByDay(events: Event[]): Array<[string, Event[]]> {
  const groups: Array<[string, Event[]]> = [];
  for (const event of events) {
    const label = dayLabel(event.occurred_at);
    if (groups.at(-1)?.[0] === label) groups.at(-1)?.[1].push(event);
    else groups.push([label, [event]]);
  }
  return groups;
}

interface InvestigationTimelineProps {
  investigationId: number;
  investigationStatus: InvestigationStatus;
  version: number;
  onShowInGraph: (nodeId: string) => void;
}

/** The "Investigation Timeline" section: what happened, newest first, from the server's stored events. */
export default function InvestigationTimeline({ investigationId, investigationStatus, version, onShowInGraph }: InvestigationTimelineProps) {
  const [category, setCategory] = useState("All");
  const [range, setRange] = useState<DateRange>("all");
  const [page, setPage] = useState(1);
  const [syncing, setSyncing] = useState(false);
  const [lastSync, setLastSync] = useState<TimelineSync | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);
  const timeline = useApiResource(
    () =>
      graphApi.timeline(investigationId, {
        page,
        pageSize: PAGE_SIZE,
        eventTypes: category === "All" ? [] : TIMELINE_CATEGORIES[category],
        from: rangeStart(range),
      }),
    [investigationId, version, page, category, range],
  );
  const closed = investigationStatus === "COMPLETED" || investigationStatus === "ARCHIVED";

  async function handleSync() {
    setSyncing(true);
    setSyncError(null);
    try {
      setLastSync(await graphApi.syncTimeline(investigationId));
      await timeline.reload();
    } catch (err) {
      setSyncError(errorText(err));
    } finally {
      setSyncing(false);
    }
  }

  const data = timeline.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const filtered = category !== "All" || range !== "all";

  return (
    <Card
      title="Investigation Timeline"
      icon={<History className="size-3.5" aria-hidden />}
      actions={
        <Button variant="secondary" className="h-8 text-xs" onClick={() => void handleSync()} disabled={syncing || closed}>
          {syncing ? <LoaderCircle className="size-3.5 animate-spin" aria-hidden /> : <RefreshCw className="size-3.5" aria-hidden />}
          Sync Timeline
        </Button>
      }
    >
      <div className="space-y-4">
        <p className="text-xs text-zinc-500">
          Events are recorded from this investigation's stored records, using each record's own time. Actions are added
          automatically; Sync Timeline backfills records created before the timeline existed.
        </p>
        {closed && <Notice tone="warning" title={`This investigation is ${investigationStatus.toLowerCase()}; the timeline is read-only.`} />}
        {syncError && <ErrorState title="Could not sync the timeline" message={syncError} />}
        {lastSync && (
          <Notice tone="success" title="Timeline synchronized.">
            {lastSync.created} new event{lastSync.created === 1 ? "" : "s"}, {lastSync.existing} already recorded.
          </Notice>
        )}
        <TimelineFilters
          category={category}
          range={range}
          onCategory={(value) => {
            setCategory(value);
            setPage(1);
          }}
          onRange={(value) => {
            setRange(value);
            setPage(1);
          }}
        />

        {timeline.error ? (
          <ErrorState
            title="Unable to load timeline."
            message={timeline.error.message}
            action={
              <Button variant="secondary" onClick={() => void timeline.reload()}>
                Retry
              </Button>
            }
          />
        ) : !data ? (
          <LoadingState message="Loading investigation timeline..." />
        ) : data.items.length === 0 ? (
          <Notice tone="info" title={filtered ? "No events match this filter." : "No timeline events yet."} />
        ) : (
          <>
            {groupByDay(data.items).map(([label, events]) => (
              <section key={label} aria-label={label}>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-zinc-400">{label}</h3>
                <ol className="relative border-l border-line pl-0 [&>li]:-ml-[15px]">
                  {events.map((event) => (
                    <TimelineEvent key={event.id} event={event} onShowInGraph={onShowInGraph} />
                  ))}
                </ol>
              </section>
            ))}
            <nav className="flex items-center justify-between gap-3 border-t border-line pt-3" aria-label="Timeline pages">
              <Button variant="secondary" className="h-8 text-xs" disabled={page <= 1 || timeline.loading} onClick={() => setPage(page - 1)}>
                <ChevronLeft className="size-3.5" aria-hidden />
                Newer
              </Button>
              <span className="text-xs text-zinc-500">
                Page {data.page} of {pages} · {data.total} events
              </span>
              <Button variant="secondary" className="h-8 text-xs" disabled={page >= pages || timeline.loading} onClick={() => setPage(page + 1)}>
                Older
                <ChevronRight className="size-3.5" aria-hidden />
              </Button>
            </nav>
          </>
        )}
      </div>
    </Card>
  );
}
