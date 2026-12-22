import { FileOutput, LoaderCircle } from "lucide-react";
import { useRef, useState } from "react";

import { useApiResource } from "../../hooks/useApiResource";
import { reportsApi } from "../../services/reports";
import { REPORT_FORMAT_LABELS, type Report, type ReportFormat } from "../../types/report";
import { errorText } from "../../utils/format";
import Button from "../ui/Button";
import Card from "../ui/Card";
import ConfirmDialog from "../ui/ConfirmDialog";
import ErrorState from "../ui/ErrorState";
import LoadingState from "../ui/LoadingState";
import Notice from "../ui/Notice";
import ReportFormatSelector from "./ReportFormatSelector";
import ReportList from "./ReportList";

/** The "Reports" tab: generate an export of the stored investigation data, then download or delete it.
 * Exports are reads, so they stay available on completed and archived investigations. */
export default function ReportsPanel({ investigationId }: { investigationId: number }) {
  const reports = useApiResource(() => reportsApi.listReports(investigationId), [investigationId]);
  const [format, setFormat] = useState<ReportFormat>("pdf");
  const [generating, setGenerating] = useState(false);
  const inFlight = useRef(false);
  const [latest, setLatest] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [downloadingId, setDownloadingId] = useState<number | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<Report | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  async function handleGenerate() {
    if (inFlight.current) return;
    inFlight.current = true;
    setGenerating(true);
    setError(null);
    setLatest(null);
    try {
      setLatest(await reportsApi.createReport(investigationId, format));
      await reports.reload();
    } catch (err) {
      setError(errorText(err));
    } finally {
      inFlight.current = false;
      setGenerating(false);
    }
  }

  async function handleDownload(report: Report) {
    setDownloadingId(report.id);
    setDownloadError(null);
    try {
      await reportsApi.downloadReport(investigationId, report);
    } catch (err) {
      setDownloadError(errorText(err));
    } finally {
      setDownloadingId(null);
    }
  }

  async function handleDelete() {
    if (!deleting) return;
    setDeleteBusy(true);
    setDeleteError(null);
    try {
      await reportsApi.deleteReport(investigationId, deleting.id);
      if (latest?.id === deleting.id) setLatest(null);
      setDeleting(null);
      await reports.reload();
    } catch (err) {
      setDeleteError(errorText(err));
    } finally {
      setDeleteBusy(false);
    }
  }

  const items = reports.data?.items ?? [];
  return (
    <Card title="Reports" icon={<FileOutput className="size-3.5" aria-hidden />}>
      <div className="space-y-5">
        <p className="text-xs text-zinc-500">
          Exports summarize and preserve the data stored in this investigation. They do not run new discovery or
          analysis, and they make no identity claims: correlations and similarity results remain investigative leads
          requiring human verification. The JSON export is the complete structured record.
        </p>

        <ReportFormatSelector value={format} disabled={generating} onChange={setFormat} />
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={() => void handleGenerate()} disabled={generating}>
            {generating ? <LoaderCircle className="size-4 animate-spin" aria-hidden /> : <FileOutput className="size-4" aria-hidden />}
            {generating ? "Generating report..." : `Generate ${REPORT_FORMAT_LABELS[format]}`}
          </Button>
        </div>
        {error && <ErrorState title="Generation failed" message={error} />}
        {latest?.status === "COMPLETED" && (
          <Notice tone="success" title="Report ready">
            <span className="flex flex-wrap items-center gap-2">
              {REPORT_FORMAT_LABELS[latest.format]} generated.
              <button type="button" className="font-medium text-zinc-200 underline-offset-4 hover:underline" onClick={() => void handleDownload(latest)}>
                Download {latest.filename}
              </button>
            </span>
          </Notice>
        )}
        {latest?.status === "FAILED" && <ErrorState title="Generation failed" message={latest.error ?? "The report could not be generated."} />}

        <div className="space-y-2">
          <h3 className="text-sm font-medium text-zinc-300">Existing reports</h3>
          {downloadError && <ErrorState title="Download failed" message={downloadError} />}
          {reports.error ? (
            <ErrorState
              title="Could not load reports"
              message={reports.error.message}
              action={
                <Button variant="secondary" onClick={() => void reports.reload()}>
                  Retry
                </Button>
              }
            />
          ) : !reports.data ? (
            <LoadingState message="Loading reports..." />
          ) : items.length === 0 ? (
            <Notice tone="info" title="No reports yet.">
              Choose a format and generate one.
            </Notice>
          ) : (
            <ReportList reports={items} downloadingId={downloadingId} onDownload={(r) => void handleDownload(r)} onDelete={setDeleting} />
          )}
        </div>
      </div>

      <ConfirmDialog
        open={deleting !== null}
        title="Delete report?"
        confirmLabel="Delete report"
        busy={deleteBusy}
        error={deleteError}
        onConfirm={() => void handleDelete()}
        onCancel={() => {
          setDeleting(null);
          setDeleteError(null);
        }}
      >
        The generated {deleting ? REPORT_FORMAT_LABELS[deleting.format] : "report"} file will be deleted. The
        investigation's data is not affected.
      </ConfirmDialog>
    </Card>
  );
}
