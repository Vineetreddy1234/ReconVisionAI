import { ArrowDown, ArrowUpDown, ChevronDown, ChevronUp } from "lucide-react";
import { useState } from "react";

import { correlationsApi } from "../../services/correlations";
import {
  CORRELATION_TYPE_LABELS,
  EVIDENCE_TYPE_LABELS,
  type Correlation,
  type EvidenceRef,
  type ReviewStatus,
} from "../../types/correlation";
import { errorText, formatDateTime } from "../../utils/format";
import Badge from "../ui/Badge";
import Button from "../ui/Button";
import ErrorState from "../ui/ErrorState";
import { isHttpsUrl } from "./EvidenceCard";
import EvidenceReviewControls, { ReviewBadge } from "./EvidenceReviewControls";

function EvidenceEnd({ evidence }: { evidence: EvidenceRef }) {
  return (
    <div className="min-w-0 rounded-md border border-line bg-surface px-3 py-2">
      <p className="text-[11px] uppercase tracking-wide text-zinc-500">{EVIDENCE_TYPE_LABELS[evidence.evidence_type]}</p>
      <p className="break-words text-sm text-zinc-200">{evidence.title}</p>
      {evidence.url && <p className="break-all font-mono text-[11px] text-zinc-500">{evidence.url}</p>}
    </div>
  );
}

const display = (value: unknown): string =>
  value === null || value === undefined
    ? "—"
    : typeof value === "object"
      ? JSON.stringify(value)
      : typeof value === "number" && !Number.isInteger(value)
        ? value.toFixed(4)
        : String(value);

interface CorrelationCardProps {
  investigationId: number;
  correlation: Correlation;
  busy: boolean;
  reviewDisabled: boolean;
  onReview: (correlation: Correlation, status: ReviewStatus) => void;
}

/** One potential correlation between two evidence items. Never presented as an identity match. */
export default function CorrelationCard({ investigationId, correlation, busy, reviewDisabled, onReview }: CorrelationCardProps) {
  const [detail, setDetail] = useState<Correlation | null>(null);
  const [open, setOpen] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const score = correlation.details.similarity_score;
  const Link = correlation.directed ? ArrowDown : ArrowUpDown;

  async function toggleDetail() {
    if (open) return setOpen(false);
    setOpen(true);
    setDetailError(null);
    try {
      setDetail(await correlationsApi.get(investigationId, correlation.id));
    } catch (err) {
      setDetailError(errorText(err));
    }
  }

  const shown = detail ?? correlation;
  return (
    <article className="flex flex-col gap-3 rounded-lg border border-line bg-panel p-4" aria-label={`${CORRELATION_TYPE_LABELS[correlation.correlation_type]} correlation`}>
      <header className="flex flex-wrap items-start justify-between gap-2">
        <Badge tone="info" className="uppercase tracking-wide">{CORRELATION_TYPE_LABELS[correlation.correlation_type]}</Badge>
        <div className="flex items-center gap-2">
          <span className="text-xs text-zinc-400" title="Strength of the observed relationship, not a probability of identity">
            Strength {correlation.strength.toFixed(2)}
          </span>
          <ReviewBadge status={correlation.status} />
        </div>
      </header>

      <div className="grid gap-1.5">
        <EvidenceEnd evidence={correlation.evidence_a} />
        <div className="flex items-center gap-2 pl-3 text-xs text-zinc-400">
          <Link className="size-3.5" aria-hidden />
          {typeof score === "number" ? `Similarity ${score.toFixed(3)}` : CORRELATION_TYPE_LABELS[correlation.correlation_type]}
        </div>
        <EvidenceEnd evidence={correlation.evidence_b} />
      </div>

      <p className="text-xs font-medium text-amber-200/90">Potential correlation · Requires human verification</p>
      <p className="text-xs text-zinc-400">{correlation.explanation}</p>

      {open && (
        <div className="rounded-md border border-line bg-surface p-3 text-xs" aria-label="Correlation detail">
          {detailError ? (
            <ErrorState title="Could not load correlation detail" message={detailError} />
          ) : (
            <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1">
              {Object.entries(shown.details).map(([key, value]) => (
                <div key={key} className="contents">
                  <dt className="text-zinc-500">{key.replaceAll("_", " ")}</dt>
                  <dd className="break-words text-zinc-300">{display(value)}</dd>
                </div>
              ))}
              <dt className="text-zinc-500">created</dt>
              <dd className="text-zinc-300">{formatDateTime(shown.created_at)}</dd>
              <dt className="text-zinc-500">reviewed</dt>
              <dd className="text-zinc-300">{formatDateTime(shown.reviewed_at)}</dd>
            </dl>
          )}
          {[shown.evidence_a.url, shown.evidence_b.url].filter(isHttpsUrl).length > 0 && (
            <p className="mt-2 text-zinc-500">Public URLs are shown as recorded; they were not visited during correlation.</p>
          )}
        </div>
      )}

      <footer className="mt-auto flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
        <Button variant="ghost" className="h-8 text-xs" onClick={() => void toggleDetail()} aria-expanded={open}>
          {open ? <ChevronUp className="size-3.5" aria-hidden /> : <ChevronDown className="size-3.5" aria-hidden />}
          {open ? "Hide Details" : "View Details"}
        </Button>
        <EvidenceReviewControls
          noun="Correlation"
          status={correlation.status}
          busy={busy}
          disabled={reviewDisabled}
          onChange={(status) => onReview(correlation, status)}
        />
      </footer>
    </article>
  );
}
