import { TIMELINE_CATEGORIES } from "../../types/timeline";
import { cn } from "../../utils/cn";

export type DateRange = "all" | "today" | "week";

const DATE_RANGES: Array<[DateRange, string]> = [
  ["all", "All time"],
  ["today", "Today"],
  ["week", "Last 7 days"],
];

/** Start of the selected range as an ISO timestamp (local midnight for "today"), or undefined. */
export function rangeStart(range: DateRange, now = new Date()): string | undefined {
  if (range === "all") return undefined;
  const start = new Date(now);
  if (range === "today") start.setHours(0, 0, 0, 0);
  else start.setTime(now.getTime() - 7 * 86400_000);
  return start.toISOString();
}

interface TimelineFiltersProps {
  category: string;
  range: DateRange;
  onCategory: (category: string) => void;
  onRange: (range: DateRange) => void;
}

const chip = "rounded-md px-2.5 py-1 text-xs font-medium transition-colors";

export default function TimelineFilters({ category, range, onCategory, onRange }: TimelineFiltersProps) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      <div role="group" aria-label="Timeline category" className="inline-flex flex-wrap rounded-lg border border-line bg-panel p-0.5">
        {["All", ...Object.keys(TIMELINE_CATEGORIES)].map((name) => (
          <button
            key={name}
            type="button"
            aria-pressed={category === name}
            onClick={() => onCategory(name)}
            className={cn(chip, category === name ? "bg-surface-strong text-zinc-100" : "text-zinc-400 hover:text-zinc-200")}
          >
            {name}
          </button>
        ))}
      </div>
      <label className="flex items-center gap-2 text-xs text-zinc-400">
        Period
        <select
          aria-label="Timeline period"
          value={range}
          onChange={(event) => onRange(event.target.value as DateRange)}
          className="h-8 rounded-lg border border-line bg-panel px-2 text-xs text-zinc-200"
        >
          {DATE_RANGES.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
