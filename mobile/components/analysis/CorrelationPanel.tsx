import { ArrowDown, ArrowUpDown, ChevronDown, ChevronUp, Network } from "lucide-react-native";
import { memo, useCallback, useState } from "react";
import { FlatList, Pressable, StyleSheet, Text, View } from "react-native";

import { useApiResource } from "../../hooks/useApiResource";
import { usePagedList } from "../../hooks/usePagedList";
import { correlationsApi } from "../../services/correlations";
import { CORRELATION_TYPE_LABELS, EVIDENCE_TYPE_LABELS, type Correlation, type CorrelationType, type EvidenceRef, type ReviewStatus } from "../../types/correlation";
import { type InvestigationStatus, isClosed } from "../../types/investigation";
import { errorText } from "../../utils/errors";
import { formatDateTime } from "../../utils/format";
import { colors, fonts } from "../../utils/theme";
import { isHttpsUrl } from "../osint/profiles";
import { Badge, Button, ErrorBox, LoadingState, Notice, styles } from "../ui";
import { LoadMore, Separator } from "./EvidencePanel";
import { ReviewBadge, ReviewControls, type StatusFilter, StatusFilterTabs, TypeFilter } from "./ReviewControls";

// Implementation details the product keeps out of the UI (model names, metric, thresholds). The web's detail view
// prints every key; the mobile app leaves these out.
const HIDDEN_DETAILS = new Set(["metric", "threshold", "model", "model_name", "model_version"]);

const display = (value: unknown): string =>
  value === null || value === undefined
    ? "—"
    : typeof value === "object"
      ? JSON.stringify(value)
      : typeof value === "number" && !Number.isInteger(value)
        ? value.toFixed(4)
        : String(value);

/** The web's "Correlations" section: deterministic, explainable potential relationships between evidence items. */
export function CorrelationPanel({ investigationId, investigationStatus }: { investigationId: number; investigationStatus: InvestigationStatus }) {
  const correlations = usePagedList((offset) => correlationsApi.list(investigationId, offset), [investigationId]);
  const evidenceCount = useApiResource(() => correlationsApi.evidenceCount(investigationId), [investigationId]);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("ALL");
  const [typeFilter, setTypeFilter] = useState<CorrelationType | "">("");
  const [busyId, setBusyId] = useState<number | null>(null);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const closed = isClosed(investigationStatus);
  const { reload, replace } = correlations;
  const { reload: reloadCount } = evidenceCount;

  const handleReview = useCallback(
    async (item: Correlation, status: ReviewStatus) => {
      setBusyId(item.id);
      setReviewError(null);
      try {
        replace(await correlationsApi.review(investigationId, item.id, status)); // the server's record, not a guess
      } catch (err) {
        setReviewError(errorText(err));
        await reload(); // e.g. changed elsewhere or the investigation was closed: show the server's state
      } finally {
        setBusyId(null);
      }
    },
    [investigationId, replace, reload],
  );

  async function pullToRefresh() {
    setRefreshing(true);
    await Promise.all([reload(), reloadCount()]);
    setRefreshing(false);
  }

  const all = correlations.items ?? [];
  // As on the web: filtered over the loaded correlations (strongest first, 100 per page).
  const items = all.filter((c) => (statusFilter === "ALL" || c.status === statusFilter) && (typeFilter === "" || c.correlation_type === typeFilter));
  const allDismissed = all.length > 0 && all.every((c) => c.status === "DISMISSED");
  let empty: string | null = null;
  if (correlations.items && all.length === 0) {
    empty = evidenceCount.data ? "The current evidence does not contain any deterministic relationships." : "No correlations have been found yet.";
  } else if (correlations.items && items.length === 0) {
    empty = "No correlations match this filter.";
  }

  const header = (
    <View style={{ gap: 14, marginBottom: 14 }}>
      <View style={local.title}>
        <Network color={colors.textMuted} size={14} />
        <Text style={local.titleText} accessibilityRole="header">
          Correlations
        </Text>
      </View>
      <Text style={styles.muted}>
        Correlations are potential relationships found by fixed rules: matching usernames, exact shared public attributes, profile links and stored
        visual-similarity scores. They are investigative leads that require human verification. A correlation never establishes that two records belong
        to the same person.
      </Text>
      {closed && (
        <Notice
          tone="warning"
          title={`This investigation is ${investigationStatus.toLowerCase()}; set it to ACTIVE to process or review evidence and correlations.`}
        />
      )}
      <StatusFilterTabs label="Correlation review status" value={statusFilter} onChange={setStatusFilter} />
      <TypeFilter label="Correlation type" labels={CORRELATION_TYPE_LABELS} value={typeFilter} onChange={setTypeFilter} />
      {correlations.items && (
        <Text style={styles.muted}>
          {items.length} of {correlations.total}
        </Text>
      )}
      {allDismissed && <Notice title="All generated correlations have been dismissed." />}
      {reviewError && <ErrorBox title="Could not update review status" message={reviewError} />}
      {correlations.error && (
        <>
          <ErrorBox title="Could not load correlations" message={correlations.error.message} />
          <Button label="Retry" variant="secondary" onPress={() => void reload()} />
        </>
      )}
      {!correlations.items && !correlations.error && <LoadingState label="Loading correlations..." />}
      {empty && !correlations.error && <Notice title={empty} />}
    </View>
  );

  return (
    <FlatList
      data={items}
      keyExtractor={(item) => String(item.id)}
      renderItem={({ item }) => (
        <CorrelationCard investigationId={investigationId} correlation={item} busy={busyId === item.id} reviewDisabled={closed} onReview={handleReview} />
      )}
      ItemSeparatorComponent={Separator}
      ListHeaderComponent={header}
      ListFooterComponent={<LoadMore list={correlations} noun="correlations" />}
      contentContainerStyle={{ padding: 20 }}
      initialNumToRender={5}
      refreshing={refreshing}
      onRefresh={() => void pullToRefresh()}
    />
  );
}

function EvidenceEnd({ evidence }: { evidence: EvidenceRef }) {
  return (
    <View style={local.end}>
      <Text style={local.endType}>{(EVIDENCE_TYPE_LABELS[evidence.evidence_type] ?? evidence.evidence_type).toUpperCase()}</Text>
      <Text style={styles.body}>{evidence.title}</Text>
      {evidence.url ? (
        <Text style={local.endUrl} selectable>
          {evidence.url}
        </Text>
      ) : null}
    </View>
  );
}

interface CorrelationCardProps {
  investigationId: number;
  correlation: Correlation;
  busy: boolean;
  reviewDisabled: boolean;
  onReview: (correlation: Correlation, status: ReviewStatus) => void;
}

/** One potential correlation between two evidence items. Never presented as an identity match. */
const CorrelationCard = memo(function CorrelationCard({ investigationId, correlation, busy, reviewDisabled, onReview }: CorrelationCardProps) {
  const [detail, setDetail] = useState<Correlation | null>(null);
  const [open, setOpen] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const typeLabel = CORRELATION_TYPE_LABELS[correlation.correlation_type] ?? correlation.correlation_type;
  const score = correlation.details.similarity_score;
  const Link = correlation.directed ? ArrowDown : ArrowUpDown;

  async function toggleDetail() {
    if (open) return setOpen(false);
    setOpen(true);
    setDetailError(null);
    try {
      setDetail(await correlationsApi.get(investigationId, correlation.id));
    } catch (err) {
      setDetailError(errorText(err));
    }
  }

  const shown = detail ?? correlation;
  const subject = `${typeLabel} correlation: ${correlation.evidence_a.title} and ${correlation.evidence_b.title}`;
  return (
    <View style={styles.card} accessibilityLabel={`${typeLabel} correlation`}>
      <View style={local.cardHeader}>
        <Badge label={typeLabel.toUpperCase()} tone="info" />
        <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
          <Text style={styles.muted} accessibilityHint="Strength of the observed relationship, not a probability of identity">
            Strength {correlation.strength.toFixed(2)}
          </Text>
          <ReviewBadge status={correlation.status} />
        </View>
      </View>
      <View style={{ gap: 6 }}>
        <EvidenceEnd evidence={correlation.evidence_a} />
        <View style={local.link}>
          <Link color={colors.textMuted} size={14} />
          <Text style={styles.muted}>{typeof score === "number" ? `Similarity ${score.toFixed(3)}` : typeLabel}</Text>
        </View>
        <EvidenceEnd evidence={correlation.evidence_b} />
      </View>
      <Text style={local.potential}>Potential correlation · Requires human verification</Text>
      <Text style={[styles.muted, { color: colors.textMuted }]}>{correlation.explanation}</Text>

      {open && (
        <View style={local.detail} accessibilityLabel="Correlation detail">
          {detailError ? (
            <ErrorBox title="Could not load correlation detail" message={detailError} />
          ) : (
            <>
              {Object.entries(shown.details)
                .filter(([key]) => !HIDDEN_DETAILS.has(key))
                .map(([key, value]) => (
                  <DetailRow key={key} label={key.replaceAll("_", " ")} value={display(value)} />
                ))}
              <DetailRow label="created" value={formatDateTime(shown.created_at)} />
              <DetailRow label="reviewed" value={formatDateTime(shown.reviewed_at)} />
            </>
          )}
          {[shown.evidence_a.url, shown.evidence_b.url].some(isHttpsUrl) && (
            <Text style={styles.muted}>Public URLs are shown as recorded; they were not visited during correlation.</Text>
          )}
        </View>
      )}

      <View style={local.footer}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={open ? "Hide Details" : "View Details"}
          accessibilityState={{ expanded: open }}
          onPress={() => void toggleDetail()}
          style={local.detailButton}
        >
          {open ? <ChevronUp color={colors.text} size={14} /> : <ChevronDown color={colors.text} size={14} />}
          <Text style={{ color: colors.text, fontSize: 13, fontWeight: "600" }}>{open ? "Hide Details" : "View Details"}</Text>
        </Pressable>
        <ReviewControls noun="Correlation" subject={subject} status={correlation.status} busy={busy} disabled={reviewDisabled} onChange={(status) => onReview(correlation, status)} />
      </View>
    </View>
  );
});

function DetailRow({ label, value }: { label: string; value: string }) {
  return (
    <View style={{ flexDirection: "row", gap: 10 }}>
      <Text style={{ color: colors.textFaint, fontSize: 12, width: 110 }}>{label}</Text>
      <Text style={{ color: colors.textMuted, fontSize: 12, flex: 1 }} selectable>
        {value}
      </Text>
    </View>
  );
}

const local = StyleSheet.create({
  title: { flexDirection: "row", alignItems: "center", gap: 6 },
  titleText: { color: colors.text, fontSize: 14, fontWeight: "600" },
  cardHeader: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 8 },
  end: { borderWidth: 1, borderColor: colors.border, borderRadius: 8, paddingHorizontal: 12, paddingVertical: 8, gap: 2, backgroundColor: colors.surface },
  endType: { color: colors.textFaint, fontSize: 11, letterSpacing: 0.6 },
  endUrl: { color: colors.textFaint, fontSize: 11, fontFamily: fonts.mono },
  link: { flexDirection: "row", alignItems: "center", gap: 6, paddingLeft: 12 },
  potential: { color: "#fde68a", fontSize: 12, fontWeight: "600" },
  detail: { borderWidth: 1, borderColor: colors.border, borderRadius: 8, padding: 12, gap: 4, backgroundColor: colors.surface },
  detailButton: { flexDirection: "row", alignItems: "center", gap: 6, alignSelf: "flex-start", minHeight: 40 },
  footer: { gap: 10, borderTopWidth: 1, borderTopColor: colors.border, paddingTop: 10 },
});
