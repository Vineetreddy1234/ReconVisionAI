import { Network } from "lucide-react";
import { useState } from "react";

import { useApiResource } from "../../hooks/useApiResource";
import { correlationsApi } from "../../services/correlations";
import { CORRELATION_TYPE_LABELS, type Correlation, type CorrelationType, type ReviewStatus } from "../../types/correlation";
import type { InvestigationStatus } from "../../types/investigation";
import { errorText } from "../../utils/format";
import Button from "../ui/Button";
import Card from "../ui/Card";
import ErrorState from "../ui/ErrorState";
import LoadingState from "../ui/LoadingState";
import Notice from "../ui/Notice";
import CorrelationList from "./CorrelationList";
import { type StatusFilter, StatusFilterTabs } from "./EvidenceReviewControls";

interface CorrelationPanelProps {
  investigationId: number;
  investigationStatus: InvestigationStatus;
  /** Bumped after every processing run. */
  version: number;
}

/** The "Correlations" section: deterministic, explainable relationships between evidence items. */
export default function CorrelationPanel({ investigationId, investigationStatus, version }: CorrelationPanelProps) {
  const correlations = useApiResource(() => correlationsApi.list(investigationId), [investigationId, version]);
  const evidenceCount = useApiResource(() => correlationsApi.evidenceCount(investigationId), [investigationId, version]);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("ALL");
  const [typeFilter, setTypeFilter] = useState<CorrelationType | "">("");
  const [busyId, setBusyId] = useState<number | null>(null);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const closed = investigationStatus === "COMPLETED" || investigationStatus === "ARCHIVED";

  async function handleReview(item: Correlation, status: ReviewStatus) {
    setBusyId(item.id);
    setReviewError(null);
    try {
      const updated = await correlationsApi.review(investigationId, item.id, status);
      const page = correlations.data;
      if (page) correlations.setData({ ...page, items: page.items.map((c) => (c.id === updated.id ? updated : c)) });
    } catch (err) {
      setReviewError(errorText(err));
    } finally {
      setBusyId(null);
    }
  }

  const all = correlations.data?.items ?? [];
  // ponytail: filtered client-side over the first 100 (strongest first); server-side filters exist if lists grow.
  const items = all.filter(
    (c) => (statusFilter === "ALL" || c.status === statusFilter) && (typeFilter === "" || c.correlation_type === typeFilter),
  );
  const allDismissed = all.length > 0 && all.every((c) => c.status === "DISMISSED");

  let empty: string | null = null;
  if (all.length === 0) {
    empty = evidenceCount.data
      ? "The current evidence does not contain any deterministic relationships."
      : "No correlations have been found yet.";
  } else if (items.length === 0) {
    empty = "No correlations match this filter.";
  }

  return (
    <Card title="Correlations" icon={<Network className="size-3.5" aria-hidden />}>
      <div className="space-y-5">
        <p className="text-xs text-zinc-500">
          Correlations are potential relationships found by fixed rules: matching usernames, exact shared public
          attributes, profile links and stored visual-similarity scores. They are investigative leads that require
          human verification. A correlation never establishes that two records belong to the same person.
        </p>

        <div className="flex flex-wrap items-center gap-3">
          <StatusFilterTabs label="Correlation review status" value={statusFilter} onChange={setStatusFilter} />
          <label className="flex items-center gap-2 text-xs text-zinc-400">
            Type
            <select
              aria-label="Correlation type"
              value={typeFilter}
              onChange={(event) => setTypeFilter(event.target.value as CorrelationType | "")}
              className="h-8 rounded-lg border border-line bg-panel px-2 text-xs text-zinc-200"
            >
              <option value="">All types</option>
              {Object.entries(CORRELATION_TYPE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {correlations.data && (
            <span className="text-xs text-zinc-500">
              {items.length} of {correlations.data.total}
            </span>
          )}
        </div>

        {allDismissed && <Notice tone="info" title="All generated correlations have been dismissed." />}
        {reviewError && <ErrorState title="Could not update review status" message={reviewError} />}
        {correlations.error ? (
          <ErrorState
            title="Could not load correlations"
            message={correlations.error.message}
            action={
              <Button variant="secondary" onClick={() => void correlations.reload()}>
                Retry
              </Button>
            }
          />
        ) : !correlations.data ? (
          <LoadingState message="Loading correlations..." />
        ) : empty ? (
          <Notice tone="info" title={empty} />
        ) : (
          <CorrelationList
            investigationId={investigationId}
            items={items}
            busyId={busyId}
            reviewDisabled={closed}
            onReview={(item, status) => void handleReview(item, status)}
          />
        )}
      </div>
    </Card>
  );
}
