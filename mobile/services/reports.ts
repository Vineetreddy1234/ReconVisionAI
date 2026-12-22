import { File, Paths } from "expo-file-system";
import * as Sharing from "expo-sharing";
import { Platform } from "react-native";

import type { Report, ReportFormat, ReportList } from "../types/report";
import { ApiError } from "../utils/errors";
import { API_PREFIX, authorizedSource, request, requestBlob } from "./api";

const base = (investigationId: number) => `${API_PREFIX}/investigations/${investigationId}/reports`;
// Generation is synchronous on the server; large PDFs can take a while (the web's timeout).
const GENERATE_TIMEOUT_MS = 300_000;

/** The server's suggested name (already sanitized); reduced again to a plain file name before touching the disk. */
export function safeFilename(report: Pick<Report, "id" | "format" | "filename">): string {
  const name = report.filename.split(/[\\/]/).pop()?.replace(/[^A-Za-z0-9._ -]/g, "_").replace(/^\.+/, "").trim();
  return name || `report-${report.id}.${report.format === "csv" ? "zip" : report.format}`;
}

/** Every Reports call (the web's reportsApi). Reports are generated, stored and authorized by the backend. */
export const reportsApi = {
  /** Newest first. */
  listReports: (investigationId: number) => request<ReportList>(base(investigationId)),
  /** Synchronous: the response is COMPLETED (ready) or FAILED with a safe message. Allowed on closed investigations. */
  createReport: (investigationId: number, format: ReportFormat) =>
    request<Report>(base(investigationId), { method: "POST", body: { format }, timeoutMs: GENERATE_TIMEOUT_MS }),
  getReport: (investigationId: number, reportId: number) => request<Report>(`${base(investigationId)}/${reportId}`),
  deleteReport: (investigationId: number, reportId: number) => request<void>(`${base(investigationId)}/${reportId}`, { method: "DELETE" }),

  /**
   * Download the file with the bearer token and hand it to the user:
   * - Expo web: as a browser download (the web app's method; the browser decides where it is saved);
   * - native: streamed by the platform straight into the app's cache (no copy of the bytes in JS), then the system
   *   share sheet (save to Files, open in a viewer, send...). Nothing is kept in app state or persistent storage.
   */
  downloadReport: async (investigationId: number, report: Report): Promise<void> => {
    const path = `${base(investigationId)}/${report.id}/download`;
    const name = safeFilename(report);
    if (Platform.OS === "web") {
      const blob = await requestBlob(path, { timeoutMs: GENERATE_TIMEOUT_MS });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = name;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
      return;
    }
    const source = authorizedSource(path);
    if (!source) throw new ApiError("Please sign in again.", 401, "unauthorized");
    let file: File;
    try {
      file = await File.downloadFileAsync(source.uri, new File(Paths.cache, name), { headers: source.headers, idempotent: true });
    } catch {
      // The platform download reports no API detail: ask the API about the report, so a 401 still signs out, a 404
      // reads "not found", etc. (all through the central client). If that works, the download itself failed.
      await reportsApi.getReport(investigationId, report.id);
      throw new ApiError("The report could not be downloaded. Please try again.", 0, "network");
    }
    if (!(await Sharing.isAvailableAsync())) throw new ApiError("Sharing files is not available on this device.", 0, "unknown");
    await Sharing.shareAsync(file.uri, { mimeType: report.mime_type, dialogTitle: name });
  },
};
