import { FileJson, FileSpreadsheet, FileText, FolderArchive, type LucideIcon } from "lucide-react";

import { REPORT_FORMATS, type ReportFormat } from "../../types/report";
import { cn } from "../../utils/cn";

export const FORMAT_ICONS: Record<ReportFormat, LucideIcon> = {
  pdf: FileText,
  json: FileJson,
  xlsx: FileSpreadsheet,
  csv: FolderArchive,
};

interface ReportFormatSelectorProps {
  value: ReportFormat;
  disabled: boolean;
  onChange: (format: ReportFormat) => void;
}

/** A radio group (keyboard: arrow keys); the selected option is marked by text and border, not colour alone. */
export default function ReportFormatSelector({ value, disabled, onChange }: ReportFormatSelectorProps) {
  return (
    <fieldset className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4" disabled={disabled}>
      <legend className="sr-only">Report format</legend>
      {REPORT_FORMATS.map(({ format, label, description }) => {
        const Icon = FORMAT_ICONS[format];
        const checked = value === format;
        return (
          <label
            key={format}
            className={cn(
              "flex cursor-pointer gap-3 rounded-lg border p-3 transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-zinc-400",
              checked ? "border-zinc-300 bg-surface-strong" : "border-line bg-panel hover:border-zinc-600",
              disabled && "cursor-not-allowed opacity-60",
            )}
          >
            <input type="radio" name="report-format" value={format} checked={checked} onChange={() => onChange(format)} className="sr-only" />
            <Icon className="mt-0.5 size-4 shrink-0 text-zinc-400" aria-hidden />
            <span className="min-w-0">
              <span className="flex items-center gap-2 text-sm font-medium text-zinc-100">
                {label}
                {checked && <span className="text-[10px] uppercase tracking-wide text-zinc-400">Selected</span>}
              </span>
              <span className="block text-xs text-zinc-500">{description}</span>
            </span>
          </label>
        );
      })}
    </fieldset>
  );
}
