import { Download, LoaderCircle, Trash2 } from "lucide-react";

import { REPORT_FORMAT_LABELS, type Report } from "../../types/report";
import { formatBytes, formatDateTime } from "../../utils/format";
import Badge from "../ui/Badge";
import Button from "../ui/Button";
import { FORMAT_ICONS } from "./ReportFormatSelector";

interface ReportListProps {
  reports: Report[];
  downloadingId: number | null;
  onDownload: (report: Report) => void;
  onDelete: (report: Report) => void;
}

function StatusBadge({ report }: { report: Report }) {
  if (report.status === "COMPLETED") return <Badge tone="success">Ready</Badge>;
  if (report.status === "FAILED") return <Badge tone="danger">Generation failed</Badge>;
  return <Badge tone="info">Generating</Badge>;
}

export default function ReportList({ reports, downloadingId, onDownload, onDelete }: ReportListProps) {
  return (
    <div className="overflow-x-auto rounded-lg border border-line">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Generated reports, newest first</caption>
        <thead className="bg-panel text-xs text-zinc-500">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">Format</th>
            <th scope="col" className="px-3 py-2 font-medium">Status</th>
            <th scope="col" className="px-3 py-2 font-medium">Created</th>
            <th scope="col" className="px-3 py-2 font-medium">Size</th>
            <th scope="col" className="px-3 py-2 font-medium"><span className="sr-only">Actions</span></th>
          </tr>
        </thead>
        <tbody>
          {reports.map((report) => {
            const Icon = FORMAT_ICONS[report.format];
            const label = REPORT_FORMAT_LABELS[report.format];
            return (
              <tr key={report.id} className="border-t border-line" aria-label={`${label} report ${report.id}`}>
                <td className="px-3 py-2 text-zinc-100">
                  <span className="flex items-center gap-2">
                    <Icon className="size-4 text-zinc-400" aria-hidden />
                    {label}
                  </span>
                </td>
                <td className="px-3 py-2">
                  <StatusBadge report={report} />
                  {report.error && <p className="mt-1 max-w-xs text-xs text-red-300">{report.error}</p>}
                </td>
                <td className="px-3 py-2 text-xs text-zinc-400">{formatDateTime(report.created_at)}</td>
                <td className="px-3 py-2 text-xs tabular-nums text-zinc-400">{report.file_size === null ? "—" : formatBytes(report.file_size)}</td>
                <td className="px-3 py-2">
                  <div className="flex justify-end gap-2">
                    {report.status === "COMPLETED" && (
                      <Button variant="secondary" className="h-8 text-xs" disabled={downloadingId === report.id} onClick={() => onDownload(report)} aria-label={`Download ${label} report ${report.id}`}>
                        {downloadingId === report.id ? <LoaderCircle className="size-3.5 animate-spin" aria-hidden /> : <Download className="size-3.5" aria-hidden />}
                        Download
                      </Button>
                    )}
                    <Button variant="ghost" className="h-8 text-xs" onClick={() => onDelete(report)} aria-label={`Delete ${label} report ${report.id}`}>
                      <Trash2 className="size-3.5" aria-hidden />
                      Delete
                    </Button>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
