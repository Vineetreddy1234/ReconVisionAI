import { FileSearch, LoaderCircle, Workflow } from "lucide-react";
import { useRef, useState } from "react";

import { useApiResource } from "../../hooks/useApiResource";
import { correlationsApi } from "../../services/correlations";
import { EVIDENCE_TYPE_LABELS, type CorrelationRun, type Evidence, type EvidenceType, type ReviewStatus } from "../../types/correlation";
import type { InvestigationStatus } from "../../types/investigation";
import { errorText } from "../../utils/format";
import Button from "../ui/Button";
import Card from "../ui/Card";
import ErrorState from "../ui/ErrorState";
import LoadingState from "../ui/LoadingState";
import Notice from "../ui/Notice";
import EvidenceList from "./EvidenceList";
import { type StatusFilter, StatusFilterTabs } from "./EvidenceReviewControls";

interface EvidencePanelProps {
  investigationId: number;
  investigationStatus: InvestigationStatus;
  /** Bumped after every processing run so both evidence and correlations reload. */
  version: number;
  onProcessed: () => void;
}

/** The "Evidence" section: generate evidence and correlations from this investigation's records, then review them. */
export default function EvidencePanel({ investigationId, investigationStatus, version, onProcessed }: EvidencePanelProps) {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("ALL");
  const [typeFilter, setTypeFilter] = useState<EvidenceType | "">("");
  const evidence = useApiResource(
    () =>
      correlationsApi.evidence(investigationId, {
        status: statusFilter === "ALL" ? undefined : statusFilter,
        evidence_type: typeFilter || undefined,
      }),
    [investigationId, version, statusFilter, typeFilter],
  );
  const [running, setRunning] = useState(false);
  const inFlight = useRef(false);
  const [lastRun, setLastRun] = useState<CorrelationRun | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [reviewError, setReviewError] = useState<string | null>(null);

  const closed = investigationStatus === "COMPLETED" || investigationStatus === "ARCHIVED";
  const filtered = statusFilter !== "ALL" || typeFilter !== "";

  async function handleProcess() {
    if (inFlight.current) return;
    inFlight.current = true;
    setRunning(true);
    setError(null);
    setLastRun(null);
    try {
      setLastRun(await correlationsApi.process(investigationId));
      onProcessed();
    } catch (err) {
      setError(errorText(err));
    } finally {
      inFlight.current = false;
      setRunning(false);
    }
  }

  async function handleReview(item: Evidence, status: ReviewStatus) {
    setBusyId(item.id);
    setReviewError(null);
    try {
      await correlationsApi.reviewEvidence(investigationId, item.id, status);
      await evidence.reload();
    } catch (err) {
      setReviewError(errorText(err));
    } finally {
      setBusyId(null);
    }
  }

  const page = evidence.data;
  return (
    <Card title="Evidence" icon={<FileSearch className="size-3.5" aria-hidden />}>
      <div className="space-y-5">
        <p className="text-xs text-zinc-500">
          Evidence is generated from what this investigation already holds: searched usernames, discovered public
          profiles, uploaded images, detected faces and stored similarity results. Each item records where it came
          from and when it was observed. Accepting evidence marks it as useful; it does not establish anyone's identity.
        </p>

        {closed && (
          <Notice
            tone="warning"
            title={`This investigation is ${investigationStatus.toLowerCase()}; set it to ACTIVE to process or review evidence and correlations.`}
          />
        )}

        <div className="flex flex-wrap items-center gap-3">
          <span className="text-xs text-zinc-500">
            Updated automatically after discovery, uploads and similarity searches.
          </span>
          <Button variant="ghost" className="h-8 px-2.5 text-xs" onClick={() => void handleProcess()} disabled={running || closed}>
            {running ? <LoaderCircle className="size-3.5 animate-spin" aria-hidden /> : <Workflow className="size-3.5" aria-hidden />}
            {running ? "Rebuilding..." : "Rebuild now"}
          </Button>
        </div>
        {error && <ErrorState title="Correlation processing failed" message={error} />}
        {lastRun && (
          <Notice tone="success" title="Processing finished.">
            Evidence: {lastRun.evidence_total} items ({lastRun.evidence_created} new). Correlations:{" "}
            {lastRun.correlations_created} new, {lastRun.correlations_existing} existing
            {lastRun.correlations_removed > 0 && `, ${lastRun.correlations_removed} no longer applicable removed`} (
            {lastRun.correlations_total} total). {lastRun.notice}
          </Notice>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <StatusFilterTabs label="Evidence review status" value={statusFilter} onChange={setStatusFilter} />
          <label className="flex items-center gap-2 text-xs text-zinc-400">
            Type
            <select
              aria-label="Evidence type"
              value={typeFilter}
              onChange={(event) => setTypeFilter(event.target.value as EvidenceType | "")}
              className="h-8 rounded-lg border border-line bg-panel px-2 text-xs text-zinc-200"
            >
              <option value="">All types</option>
              {Object.entries(EVIDENCE_TYPE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {page && <span className="text-xs text-zinc-500">{page.total} item{page.total === 1 ? "" : "s"}</span>}
        </div>

        {reviewError && <ErrorState title="Could not update review status" message={reviewError} />}
        {evidence.error ? (
          <ErrorState
            title="Could not load evidence"
            message={evidence.error.message}
            action={
              <Button variant="secondary" onClick={() => void evidence.reload()}>
                Retry
              </Button>
            }
          />
        ) : !page ? (
          <LoadingState message="Loading evidence..." />
        ) : page.items.length === 0 ? (
          <Notice tone="info" title={filtered ? "No evidence matches this filter." : "No evidence has been generated yet."}>
            {!filtered && "Use Process Evidence & Correlations to generate it from this investigation's records."}
          </Notice>
        ) : (
          <>
            <EvidenceList items={page.items} busyId={busyId} reviewDisabled={closed} onReview={(item, status) => void handleReview(item, status)} />
            {page.total > page.items.length && (
              <p className="text-xs text-zinc-500">
                Showing the first {page.items.length} of {page.total}. Use the filters to narrow the list.
              </p>
            )}
          </>
        )}
      </div>
    </Card>
  );
}
