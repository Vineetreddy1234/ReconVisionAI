// Mirrors backend/app/schemas/report.py (kept identical to frontend/src/types/report.ts).

export type ReportFormat = "pdf" | "json" | "xlsx" | "csv";
/** COMPLETED means the file is ready to download. */
export type ReportStatus = "PENDING" | "GENERATING" | "COMPLETED" | "FAILED";

export interface Report {
  id: number;
  investigation_id: number;
  format: ReportFormat;
  status: ReportStatus;
  created_at: string;
  generated_at: string | null;
  file_size: number | null;
  sha256: string | null;
  mime_type: string;
  /** Suggested download name, already sanitized by the server. */
  filename: string;
  error: string | null;
}

export interface ReportList {
  items: Report[];
  total: number;
}

export interface ReportCreateRequest {
  format: ReportFormat;
}

export const REPORT_FORMATS: Array<{ format: ReportFormat; label: string; description: string }> = [
  { format: "pdf", label: "PDF Report", description: "Professional human-readable report with methodology notes" },
  { format: "json", label: "JSON Export", description: "Complete structured export of the investigation" },
  { format: "xlsx", label: "XLSX Workbook", description: "One workbook: summary plus a sheet per table" },
  { format: "csv", label: "CSV Package", description: "ZIP of CSV files, one per table" },
];

export const REPORT_FORMAT_LABELS: Record<ReportFormat, string> = Object.fromEntries(
  REPORT_FORMATS.map(({ format, label }) => [format, label]),
) as Record<ReportFormat, string>;
