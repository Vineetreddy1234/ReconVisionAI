import type { Report, ReportFormat, ReportList } from "../types/report";
import { API_PREFIX, request, requestBlob } from "./api";

const base = (investigationId: number) => `${API_PREFIX}/investigations/${investigationId}/reports`;
// Generation is synchronous on the server; large PDFs can take a while.
const GENERATE_TIMEOUT_MS = 300_000;

export const reportsApi = {
  listReports: (investigationId: number) => request<ReportList>(base(investigationId)),
  createReport: (investigationId: number, format: ReportFormat) =>
    request<Report>(base(investigationId), { method: "POST", body: { format }, timeoutMs: GENERATE_TIMEOUT_MS }),
  getReport: (investigationId: number, reportId: number) => request<Report>(`${base(investigationId)}/${reportId}`),
  /** Fetches the file with the bearer token and hands it to the browser as a download. */
  downloadReport: async (investigationId: number, report: Report) => {
    const blob = await requestBlob(`${base(investigationId)}/${report.id}/download`, { timeoutMs: GENERATE_TIMEOUT_MS });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = report.filename; // a display name only; the browser decides where it is saved
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  },
  deleteReport: (investigationId: number, reportId: number) =>
    request<void>(`${base(investigationId)}/${reportId}`, { method: "DELETE" }),
};
