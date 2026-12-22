import { Check, RotateCcw, X } from "lucide-react";

import { REVIEW_LABELS, type ReviewStatus } from "../../types/correlation";
import { cn } from "../../utils/cn";
import Badge, { type BadgeTone } from "../ui/Badge";
import Button from "../ui/Button";

const STATUS_TONES: Record<ReviewStatus, BadgeTone> = { UNREVIEWED: "neutral", ACCEPTED: "success", DISMISSED: "warning" };

export function ReviewBadge({ status }: { status: ReviewStatus }) {
  return <Badge tone={STATUS_TONES[status]}>{REVIEW_LABELS[status]}</Badge>;
}

interface ReviewControlsProps {
  /** "Evidence" or "Correlation": buttons read "Accept Correlation" etc. Never "Confirm Identity". */
  noun: string;
  status: ReviewStatus;
  busy: boolean;
  disabled: boolean;
  onChange: (status: ReviewStatus) => void;
}

/** Human review: accepting marks an item as useful for this investigation; it does not establish identity. */
export default function EvidenceReviewControls({ noun, status, busy, disabled, onChange }: ReviewControlsProps) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      {status !== "ACCEPTED" && (
        <Button variant="secondary" className="h-8 text-xs" disabled={busy || disabled} onClick={() => onChange("ACCEPTED")}>
          <Check className="size-3.5" aria-hidden />
          Accept {noun}
        </Button>
      )}
      {status !== "DISMISSED" && (
        <Button variant="secondary" className="h-8 text-xs" disabled={busy || disabled} onClick={() => onChange("DISMISSED")}>
          <X className="size-3.5" aria-hidden />
          Dismiss {noun}
        </Button>
      )}
      {status !== "UNREVIEWED" && (
        <Button variant="ghost" className="h-8 text-xs" disabled={busy || disabled} onClick={() => onChange("UNREVIEWED")}>
          <RotateCcw className="size-3.5" aria-hidden />
          Mark Unreviewed
        </Button>
      )}
    </div>
  );
}

export type StatusFilter = "ALL" | ReviewStatus;

const FILTERS: Array<[StatusFilter, string]> = [
  ["ALL", "All"],
  ["UNREVIEWED", "Unreviewed"],
  ["ACCEPTED", "Accepted"],
  ["DISMISSED", "Dismissed"],
];

export function StatusFilterTabs({ label, value, onChange }: { label: string; value: StatusFilter; onChange: (value: StatusFilter) => void }) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-lg border border-line bg-panel p-0.5">
      {FILTERS.map(([key, text]) => (
        <button
          key={key}
          type="button"
          aria-pressed={value === key}
          onClick={() => onChange(key)}
          className={cn(
            "rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
            value === key ? "bg-surface-strong text-zinc-100" : "text-zinc-400 hover:text-zinc-200",
          )}
        >
          {text}
        </button>
      ))}
    </div>
  );
}
