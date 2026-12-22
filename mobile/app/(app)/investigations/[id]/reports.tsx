import { FileOutput } from "lucide-react-native";
import { useCallback, useRef, useState } from "react";
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { formatLabel, ReportFormatSelector, ReportRow } from "../../../../components/reports/ReportItems";
import { Button, ConfirmSheet, ErrorBox, LoadingState, Notice, styles } from "../../../../components/ui";
import { useWorkspace } from "../../../../context/workspaceContext";
import { useApiResource } from "../../../../hooks/useApiResource";
import { reportsApi } from "../../../../services/reports";
import type { Report, ReportFormat } from "../../../../types/report";
import { errorText } from "../../../../utils/errors";
import { colors } from "../../../../utils/theme";

/**
 * "Reports" (the web's ReportsPanel): generate an export of the stored investigation data, then download or delete it.
 * Exports are reads, so they stay available on completed and archived investigations (as on the web and backend).
 * The list holds metadata only; file bytes exist only during a download.
 */
export default function ReportsScreen() {
  const { investigation } = useWorkspace();
  const id = investigation.id;
  const reports = useApiResource(() => reportsApi.listReports(id), [id]);
  const [format, setFormat] = useState<ReportFormat>("pdf");
  const [generating, setGenerating] = useState(false);
  const inFlight = useRef(false); // blocks a second tap before the re-render disables the button
  const [latest, setLatest] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [downloadingId, setDownloadingId] = useState<number | null>(null);
  const downloading = useRef(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<Report | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const { reload } = reports;

  async function handleGenerate() {
    if (inFlight.current) return;
    inFlight.current = true;
    setGenerating(true);
    setError(null);
    setLatest(null);
    try {
      setLatest(await reportsApi.createReport(id, format));
      await reload();
    } catch (err) {
      setError(errorText(err));
    } finally {
      inFlight.current = false;
      setGenerating(false);
    }
  }

  const handleDownload = useCallback(
    async (report: Report) => {
      if (downloading.current) return;
      downloading.current = true;
      setDownloadingId(report.id);
      setDownloadError(null);
      try {
        await reportsApi.downloadReport(id, report);
      } catch (err) {
        setDownloadError(errorText(err));
      } finally {
        downloading.current = false;
        setDownloadingId(null);
      }
    },
    [id],
  );

  async function handleDelete() {
    if (!deleting || deleteBusy) return;
    setDeleteBusy(true);
    setDeleteError(null);
    try {
      await reportsApi.deleteReport(id, deleting.id);
      if (latest?.id === deleting.id) setLatest(null);
      setDeleting(null);
      await reload();
    } catch (err) {
      setDeleteError(errorText(err)); // the report stays listed: nothing is removed locally
    } finally {
      setDeleteBusy(false);
    }
  }

  async function pullToRefresh() {
    setRefreshing(true);
    await reload();
    setRefreshing(false);
  }

  const items = reports.data?.items ?? [];
  const header = (
    <View style={{ gap: 14, marginBottom: 14 }}>
      <View style={local.title}>
        <FileOutput color={colors.textMuted} size={14} />
        <Text style={local.titleText} accessibilityRole="header">
          Reports
        </Text>
      </View>
      <Text style={styles.muted}>
        Exports summarize and preserve the data stored in this investigation. They do not run new discovery or analysis, and they make no identity
        claims: correlations and similarity results remain investigative leads requiring human verification. The JSON export is the complete
        structured record.
      </Text>
      <ReportFormatSelector value={format} disabled={generating} onChange={setFormat} />
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={generating ? "Generating report..." : `Generate ${formatLabel(format)}`}
        accessibilityState={{ disabled: generating, busy: generating }}
        disabled={generating}
        onPress={() => void handleGenerate()}
        style={({ pressed }) => [styles.button, styles.buttonPrimary, local.generate, generating && styles.buttonDisabled, pressed && styles.buttonPressed]}
      >
        {generating ? <ActivityIndicator size="small" color={colors.background} /> : <FileOutput color={colors.background} size={16} />}
        <Text style={[styles.buttonText, styles.buttonTextPrimary]}>{generating ? "Generating report..." : `Generate ${formatLabel(format)}`}</Text>
      </Pressable>
      {error && <ErrorBox title="Generation failed" message={error} />}
      {latest?.status === "COMPLETED" && (
        <Notice tone="success" title="Report ready" message={`${formatLabel(latest.format)} generated.`}>
          <Pressable accessibilityRole="button" accessibilityLabel={`Download ${latest.filename}`} onPress={() => void handleDownload(latest)} style={{ alignSelf: "flex-start", minHeight: 32, justifyContent: "center" }}>
            <Text style={{ color: "#e4e4e7", fontSize: 12, fontWeight: "500" }}>Download {latest.filename}</Text>
          </Pressable>
        </Notice>
      )}
      {latest?.status === "FAILED" && <ErrorBox title="Generation failed" message={latest.error ?? "The report could not be generated."} />}

      <Text style={[styles.body, { fontWeight: "500", color: colors.textSoft, marginTop: 6 }]} accessibilityRole="header">
        Existing reports
      </Text>
      {downloadError && <ErrorBox title="Download failed" message={downloadError} />}
      {reports.error && (
        <>
          <ErrorBox title="Could not load reports" message={reports.error.message} />
          <Button label="Retry" variant="secondary" onPress={() => void reload()} />
        </>
      )}
      {!reports.data && !reports.error && <LoadingState label="Loading reports..." />}
      {reports.data && items.length === 0 && !reports.error && <Notice title="No reports yet." message="Choose a format and generate one." />}
    </View>
  );

  return (
    <SafeAreaView style={styles.screen} edges={["bottom"]}>
      <FlatList
        data={items}
        keyExtractor={(report) => String(report.id)}
        renderItem={({ item }) => <ReportRow report={item} downloading={downloadingId === item.id} onDownload={(report) => void handleDownload(report)} onDelete={setDeleting} />}
        ItemSeparatorComponent={Separator}
        ListHeaderComponent={header}
        contentContainerStyle={{ padding: 20 }}
        refreshing={refreshing}
        onRefresh={() => void pullToRefresh()}
      />
      <ConfirmSheet
        visible={deleting !== null}
        title="Delete report?"
        confirmLabel="Delete report"
        busy={deleteBusy}
        error={deleteError}
        onConfirm={() => void handleDelete()}
        onCancel={() => {
          setDeleting(null);
          setDeleteError(null);
        }}
        message={`The generated ${deleting ? formatLabel(deleting.format) : "report"} file will be deleted. The investigation's data is not affected.`}
      />
    </SafeAreaView>
  );
}

function Separator() {
  return <View style={{ height: 12 }} />;
}

const local = StyleSheet.create({
  title: { flexDirection: "row", alignItems: "center", gap: 6 },
  titleText: { color: colors.text, fontSize: 14, fontWeight: "600" },
  generate: { flexDirection: "row", gap: 8 },
});
