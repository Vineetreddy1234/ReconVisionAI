import { Download, FileJson, FileSpreadsheet, FileText, FolderArchive, Trash2 } from "lucide-react-native";
import { memo } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";

import { REPORT_FORMAT_LABELS, REPORT_FORMATS, type Report, type ReportFormat } from "../../types/report";
import { formatBytes, formatDateTime } from "../../utils/format";
import { colors } from "../../utils/theme";
import { Badge, styles } from "../ui";

const FORMAT_ICONS: Record<ReportFormat, typeof FileText> = { pdf: FileText, json: FileJson, xlsx: FileSpreadsheet, csv: FolderArchive };

/** A format the backend may add later reads as its own name instead of crashing. */
export const formatLabel = (format: string) => REPORT_FORMAT_LABELS[format as ReportFormat] ?? format.toUpperCase();

/** The web's format radio group: one format at a time, the selection marked by text and border (not colour alone). */
export function ReportFormatSelector({ value, disabled, onChange }: { value: ReportFormat; disabled: boolean; onChange: (format: ReportFormat) => void }) {
  return (
    <View style={{ gap: 8 }} accessibilityRole="radiogroup" accessibilityLabel="Report format">
      {REPORT_FORMATS.map(({ format, label, description }) => {
        const Icon = FORMAT_ICONS[format];
        const checked = value === format;
        return (
          <Pressable
            key={format}
            accessibilityRole="radio"
            accessibilityLabel={label}
            accessibilityHint={description}
            accessibilityState={{ checked, disabled }}
            disabled={disabled}
            onPress={() => onChange(format)}
            style={[local.option, checked && local.optionChecked, disabled && { opacity: 0.6 }]}
          >
            <Icon color={colors.textMuted} size={18} />
            <View style={{ flex: 1, gap: 2 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                <Text style={[styles.body, { fontWeight: "600", fontSize: 14 }]}>{label}</Text>
                {checked && <Text style={local.selected}>SELECTED</Text>}
              </View>
              <Text style={styles.muted}>{description}</Text>
            </View>
          </Pressable>
        );
      })}
    </View>
  );
}

/** The web's status badge; an unknown future status reads "Unknown" (never "Ready"). */
function StatusBadge({ report }: { report: Report }) {
  if (report.status === "COMPLETED") return <Badge label="Ready" tone="success" />;
  if (report.status === "FAILED") return <Badge label="Generation failed" tone="danger" />;
  if (report.status === "PENDING" || report.status === "GENERATING") return <Badge label="Generating" tone="info" />;
  return <Badge label="Unknown" />;
}

interface ReportRowProps {
  report: Report;
  downloading: boolean;
  onDownload: (report: Report) => void;
  onDelete: (report: Report) => void;
}

/** One generated report (the web's ReportList row): format, status, created, size; Download (when ready) and Delete. */
export const ReportRow = memo(function ReportRow({ report, downloading, onDownload, onDelete }: ReportRowProps) {
  const label = formatLabel(report.format);
  const Icon = FORMAT_ICONS[report.format as ReportFormat] ?? FileText;
  return (
    <View style={styles.card} accessibilityLabel={`${label} report ${report.id}`}>
      <View style={local.head}>
        <Icon color={colors.textMuted} size={18} />
        <Text style={[styles.body, { flex: 1, fontWeight: "600" }]}>{label}</Text>
        <StatusBadge report={report} />
      </View>
      {report.error ? <Text style={{ color: "#fca5a5", fontSize: 12 }}>{report.error}</Text> : null}
      <Text style={styles.muted}>
        Created {formatDateTime(report.created_at)} · {report.file_size === null ? "—" : formatBytes(report.file_size)}
      </Text>
      <View style={local.actions}>
        {report.status === "COMPLETED" && (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`Download ${label} report ${report.id}`}
            accessibilityState={{ disabled: downloading, busy: downloading }}
            disabled={downloading}
            onPress={() => onDownload(report)}
            style={({ pressed }) => [local.action, local.secondary, { flex: 1 }, downloading && styles.buttonDisabled, pressed && styles.buttonPressed]}
          >
            {downloading ? <ActivityIndicator size="small" color={colors.text} /> : <Download color={colors.text} size={16} />}
            <Text style={local.actionText}>Download</Text>
          </Pressable>
        )}
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Delete ${label} report ${report.id}`}
          onPress={() => onDelete(report)}
          style={({ pressed }) => [local.action, pressed && styles.buttonPressed]}
        >
          <Trash2 color={colors.textMuted} size={16} />
          <Text style={[local.actionText, { color: colors.textMuted }]}>Delete</Text>
        </Pressable>
      </View>
    </View>
  );
});

const local = StyleSheet.create({
  option: { flexDirection: "row", alignItems: "flex-start", gap: 12, padding: 12, borderWidth: 1, borderColor: colors.border, borderRadius: 12 },
  optionChecked: { borderColor: colors.textMuted, backgroundColor: colors.surfaceStrong },
  selected: { color: colors.textMuted, fontSize: 10, letterSpacing: 0.8, fontWeight: "600" },
  head: { flexDirection: "row", alignItems: "center", gap: 10 },
  actions: { flexDirection: "row", gap: 8, marginTop: 4 },
  action: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, minHeight: 44, paddingHorizontal: 14, borderRadius: 8 },
  // The web: Download is a secondary button, Delete a ghost one.
  secondary: { borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surfaceStrong },
  actionText: { color: colors.text, fontSize: 14, fontWeight: "500" },
});
