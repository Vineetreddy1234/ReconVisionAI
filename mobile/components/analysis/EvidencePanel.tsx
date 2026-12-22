import { ExternalLink, FileSearch, Workflow } from "lucide-react-native";
import { memo, useCallback, useRef, useState } from "react";
import { ActivityIndicator, FlatList, Linking, Pressable, StyleSheet, Text, View } from "react-native";

import { usePagedList } from "../../hooks/usePagedList";
import { correlationsApi } from "../../services/correlations";
import { EVIDENCE_TYPE_LABELS, type CorrelationRun, type Evidence, type EvidenceType, type ReviewStatus } from "../../types/correlation";
import { type InvestigationStatus, isClosed } from "../../types/investigation";
import { errorText } from "../../utils/errors";
import { formatDateTime } from "../../utils/format";
import { colors, fonts } from "../../utils/theme";
import { isHttpsUrl } from "../osint/profiles";
import { Badge, Button, ErrorBox, LoadingState, Notice, styles } from "../ui";
import { ReviewBadge, ReviewControls, type StatusFilter, StatusFilterTabs, TypeFilter } from "./ReviewControls";

const SUBJECT_LABELS: Record<Evidence["subject"]["type"], string> = {
  USERNAME_INPUT: "Investigation input",
  PROFILE: "Discovered profile",
  IMAGE: "Uploaded image",
  FACE: "Detected face",
  SIMILARITY_RESULT: "Similarity result",
};

const text = (value: unknown) => (typeof value === "string" || typeof value === "number" ? String(value) : null);

type Row = [label: string, value: string | null, kind?: "url" | "mono"];

/** Where the evidence came from, per type: exactly the web's provenance rows (no storage paths, no model details). */
function provenance(evidence: Evidence): Row[] {
  const d = evidence.details;
  const origin =
    evidence.source?.name ??
    (evidence.evidence_type === "USERNAME" ? "Investigator input" : evidence.evidence_type === "IMAGE" ? "Investigator upload" : "Local analysis");
  const rows: Row[] = [["Source", origin]];
  if (evidence.url) rows.push(["URL", evidence.url, "url"]);
  if (evidence.evidence_type === "IMAGE") {
    rows.push(["Image", text(d.file_name)], ["Faces", text(d.face_count)]);
    if (evidence.sha256) rows.push(["SHA-256", evidence.sha256, "mono"]);
  }
  if (evidence.evidence_type === "FACE") rows.push(["Image", text(d.image_file_name)], ["Face", text(d.face_index)]);
  if (evidence.evidence_type === "SIMILARITY_RESULT") {
    rows.push(
      ["Similarity", typeof d.similarity_score === "number" ? d.similarity_score.toFixed(3) : "—"],
      ["Faces", `query face ${text(d.query_face_id)} vs face ${text(d.candidate_face_id)}`],
    );
  }
  rows.push(["Related entity", `${SUBJECT_LABELS[evidence.subject.type] ?? evidence.subject.type} #${evidence.subject.id}`]);
  rows.push(["Observed", formatDateTime(evidence.observed_at)]);
  return rows;
}

interface EvidencePanelProps {
  investigationId: number;
  investigationStatus: InvestigationStatus;
  /** After a processing run (evidence and correlations changed on the server). */
  onProcessed: () => void;
}

/** The web's "Evidence" section: rebuild evidence and correlations from this investigation's records, then review them. */
export function EvidencePanel({ investigationId, investigationStatus, onProcessed }: EvidencePanelProps) {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("ALL");
  const [typeFilter, setTypeFilter] = useState<EvidenceType | "">("");
  const evidence = usePagedList(
    (offset) =>
      correlationsApi.evidence(investigationId, { status: statusFilter === "ALL" ? undefined : statusFilter, evidence_type: typeFilter || undefined }, offset),
    [investigationId, statusFilter, typeFilter],
  );
  const [running, setRunning] = useState(false);
  const inFlight = useRef(false); // blocks a second tap before the re-render disables the button
  const [lastRun, setLastRun] = useState<CorrelationRun | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const closed = isClosed(investigationStatus);
  const filtered = statusFilter !== "ALL" || typeFilter !== "";
  const { reload } = evidence;

  async function handleProcess() {
    if (inFlight.current) return;
    inFlight.current = true;
    setRunning(true);
    setError(null);
    setLastRun(null);
    try {
      setLastRun(await correlationsApi.process(investigationId));
      onProcessed();
      await reload();
    } catch (err) {
      setError(errorText(err)); // the list already shown stays
    } finally {
      inFlight.current = false;
      setRunning(false);
    }
  }

  const handleReview = useCallback(
    async (item: Evidence, status: ReviewStatus) => {
      setBusyId(item.id);
      setReviewError(null);
      try {
        await correlationsApi.reviewEvidence(investigationId, item.id, status);
      } catch (err) {
        setReviewError(errorText(err));
      } finally {
        setBusyId(null);
      }
      // As on the web: show the server's state afterwards (also after a failure, e.g. a concurrent change or a closed investigation).
      await reload();
    },
    [investigationId, reload],
  );

  async function pullToRefresh() {
    setRefreshing(true);
    await reload();
    setRefreshing(false);
  }

  const header = (
    <View style={{ gap: 14, marginBottom: 14 }}>
      <View style={local.title}>
        <FileSearch color={colors.textMuted} size={14} />
        <Text style={local.titleText} accessibilityRole="header">
          Evidence
        </Text>
      </View>
      <Text style={styles.muted}>
        Evidence is generated from what this investigation already holds: searched usernames, discovered public profiles, uploaded images, detected
        faces and stored similarity results. Each item records where it came from and when it was observed. Accepting evidence marks it as useful; it
        does not establish anyone&apos;s identity.
      </Text>
      {closed && (
        <Notice
          tone="warning"
          title={`This investigation is ${investigationStatus.toLowerCase()}; set it to ACTIVE to process or review evidence and correlations.`}
        />
      )}
      <Text style={styles.muted}>Updated automatically after discovery, uploads and similarity searches.</Text>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={running ? "Rebuilding..." : "Rebuild now"}
        accessibilityState={{ disabled: running || closed, busy: running }}
        disabled={running || closed}
        onPress={() => void handleProcess()}
        style={({ pressed }) => [styles.button, local.rebuild, (running || closed) && styles.buttonDisabled, pressed && styles.buttonPressed]}
      >
        {running ? <ActivityIndicator size="small" color={colors.textMuted} /> : <Workflow color={colors.textMuted} size={14} />}
        <Text style={[styles.buttonText, { color: colors.textMuted, fontSize: 12 }]}>{running ? "Rebuilding..." : "Rebuild now"}</Text>
      </Pressable>
      {error && <ErrorBox title="Correlation processing failed" message={error} />}
      {lastRun && (
        <Notice
          tone="success"
          title="Processing finished."
          message={`Evidence: ${lastRun.evidence_total} items (${lastRun.evidence_created} new). Correlations: ${lastRun.correlations_created} new, ${lastRun.correlations_existing} existing${lastRun.correlations_removed > 0 ? `, ${lastRun.correlations_removed} no longer applicable removed` : ""} (${lastRun.correlations_total} total). ${lastRun.notice}`}
        />
      )}
      <StatusFilterTabs label="Evidence review status" value={statusFilter} onChange={setStatusFilter} />
      <TypeFilter label="Evidence type" labels={EVIDENCE_TYPE_LABELS} value={typeFilter} onChange={setTypeFilter} />
      {evidence.items && (
        <Text style={styles.muted}>
          {evidence.total} item{evidence.total === 1 ? "" : "s"}
        </Text>
      )}
      {reviewError && <ErrorBox title="Could not update review status" message={reviewError} />}
      {evidence.error && (
        <>
          <ErrorBox title="Could not load evidence" message={evidence.error.message} />
          <Button label="Retry" variant="secondary" onPress={() => void reload()} />
        </>
      )}
      {!evidence.items && !evidence.error && <LoadingState label="Loading evidence..." />}
    </View>
  );

  return (
    <FlatList
      data={evidence.items ?? []}
      keyExtractor={(item) => String(item.id)}
      renderItem={({ item }) => <EvidenceCard evidence={item} busy={busyId === item.id} reviewDisabled={closed} onReview={handleReview} />}
      ItemSeparatorComponent={Separator}
      ListHeaderComponent={header}
      ListEmptyComponent={
        evidence.items && !evidence.error ? (
          <Notice
            title={filtered ? "No evidence matches this filter." : "No evidence has been generated yet."}
            message={filtered ? null : "Use Process Evidence & Correlations to generate it from this investigation's records."}
          />
        ) : null
      }
      ListFooterComponent={<LoadMore list={evidence} noun="evidence" />}
      contentContainerStyle={{ padding: 20 }}
      initialNumToRender={6}
      refreshing={refreshing}
      onRefresh={() => void pullToRefresh()}
    />
  );
}

interface EvidenceCardProps {
  evidence: Evidence;
  busy: boolean;
  reviewDisabled: boolean;
  onReview: (evidence: Evidence, status: ReviewStatus) => void;
}

const EvidenceCard = memo(function EvidenceCard({ evidence, busy, reviewDisabled, onReview }: EvidenceCardProps) {
  return (
    <View style={styles.card} accessibilityLabel={`Evidence: ${evidence.title}`}>
      <View style={local.cardHeader}>
        <View style={{ flex: 1, gap: 8 }}>
          <Badge label={(EVIDENCE_TYPE_LABELS[evidence.evidence_type] ?? evidence.evidence_type).toUpperCase()} tone="info" />
          <Text style={[styles.body, { fontWeight: "600" }]}>{evidence.title}</Text>
        </View>
        <ReviewBadge status={evidence.status} />
      </View>
      {evidence.description ? <Text style={styles.muted}>{evidence.description}</Text> : null}
      <View style={{ gap: 4 }}>
        {provenance(evidence).map(([label, value, kind]) => (
          <View key={label} style={local.row}>
            <Text style={local.rowLabel}>{label}</Text>
            {kind === "url" && isHttpsUrl(value) ? (
              <Pressable accessibilityRole="link" accessibilityLabel={`Open ${value}`} onPress={() => void Linking.openURL(value).catch(() => undefined)} style={local.link}>
                <Text style={local.rowValue}>{value}</Text>
                <ExternalLink color={colors.textMuted} size={12} />
              </Pressable>
            ) : (
              <Text style={[local.rowValue, kind === "mono" && { fontFamily: fonts.mono }]} selectable>
                {value ?? "—"}
              </Text>
            )}
          </View>
        ))}
      </View>
      <View style={local.footer}>
        <Text style={styles.muted}>Created {formatDateTime(evidence.created_at)}</Text>
        <ReviewControls noun="Evidence" subject={evidence.title} status={evidence.status} busy={busy} disabled={reviewDisabled} onChange={(status) => onReview(evidence, status)} />
      </View>
    </View>
  );
});

/** "Showing X of Y" and the next backend page on request (no infinite-scroll request storms). */
export function LoadMore({ list, noun }: { list: { items: unknown[] | null; total: number; hasMore: boolean; loadingMore: boolean; moreError: string | null; loadMore: () => Promise<void> }; noun: string }) {
  if (!list.items || !list.hasMore) return null;
  return (
    <View style={{ gap: 10, marginTop: 14 }}>
      <Text style={styles.muted}>
        Showing {list.items.length} of {list.total} {noun}.
      </Text>
      {list.moreError && <ErrorBox title="Could not load more" message={list.moreError} />}
      <Button label="Load more" variant="secondary" loading={list.loadingMore} onPress={() => void list.loadMore()} />
    </View>
  );
}

export function Separator() {
  return <View style={{ height: 12 }} />;
}

const local = StyleSheet.create({
  title: { flexDirection: "row", alignItems: "center", gap: 6 },
  titleText: { color: colors.text, fontSize: 14, fontWeight: "600" },
  rebuild: { flexDirection: "row", gap: 6, alignSelf: "flex-start", paddingHorizontal: 10 }, // the web ghost button
  cardHeader: { flexDirection: "row", alignItems: "flex-start", gap: 8 },
  row: { flexDirection: "row", gap: 10 },
  rowLabel: { color: colors.textFaint, fontSize: 12, width: 96 },
  rowValue: { color: colors.textMuted, fontSize: 12, flex: 1 },
  link: { flex: 1, flexDirection: "row", alignItems: "center", gap: 4 },
  footer: { gap: 10, borderTopWidth: 1, borderTopColor: colors.border, paddingTop: 10 },
});
