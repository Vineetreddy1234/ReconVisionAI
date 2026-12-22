import { Check, Radar } from "lucide-react-native";
import { useRef, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";

import type { Resource } from "../../hooks/useApiResource";
import { osintApi } from "../../services/osint";
import { type InvestigationStatus, isClosed } from "../../types/investigation";
import type { CheckResult, DiscoveryRun, DiscoveryStatus, FailureReason } from "../../types/osint";
import { errorText } from "../../utils/errors";
import { formatRelative } from "../../utils/format";
import { colors, fonts } from "../../utils/theme";
import { Badge, Button, ErrorBox, LoadingState, Notice, styles } from "../ui";

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? "" : "s"}`;

// The web's labels (frontend/src/components/investigation/ConnectorStatus.tsx).
export const FAILURE_LABELS: Record<FailureReason, string> = {
  TIMEOUT: "Timed out",
  NETWORK_ERROR: "Network error",
  RATE_LIMITED: "Rate limited",
  ACCESS_DENIED: "Access denied by source",
  SERVER_ERROR: "Source error",
  UNEXPECTED_STATUS: "Unexpected response",
  INVALID_RESPONSE: "Unreadable response",
  RESPONSE_TOO_LARGE: "Response too large",
  BLOCKED_DESTINATION: "Blocked by safety rules",
  UNSUPPORTED_USERNAME: "Username not supported",
  INTERNAL_ERROR: "Internal error",
};

interface DiscoveryPanelProps {
  investigationId: number;
  investigationStatus: InvestigationStatus;
  discovery: Resource<DiscoveryStatus>;
  /** After a run: reload the workspace and the profiles (the backend stored the results). */
  onDiscovered: () => Promise<unknown>;
  /** Bumped when a username is removed: the last run's notice is then out of date (as on the web). */
  removals: number;
}

/**
 * The web's "OSINT Results" card: totals, the sources to search, Run OSINT Discovery and its outcome, and every
 * source's latest answer per username. The backend runs the search (one synchronous request) and enforces
 * every rule (closed investigations 409, rate limit 429); the app only asks once and shows the answer.
 */
export function DiscoveryPanel({ investigationId, investigationStatus, discovery, onDiscovered, removals }: DiscoveryPanelProps) {
  const [running, setRunning] = useState(false);
  const inFlight = useRef(false); // blocks a second tap before the re-render disables the button
  const [lastRun, setLastRun] = useState<DiscoveryRun | null>(null);
  const [error, setError] = useState<string | null>(null);
  // The investigator's choice of sources; until they change it, every source that is set up is chosen.
  const [chosen, setChosen] = useState<string[] | null>(null);
  const [seenRemovals, setSeenRemovals] = useState(removals);
  if (seenRemovals !== removals) {
    setSeenRemovals(removals);
    setLastRun(null);
  }

  const status = discovery.data;
  const sources = status?.sources ?? [];
  const selected = chosen ?? sources.filter((source) => source.configured).map((source) => source.key);
  const closed = isClosed(investigationStatus);
  const busyElsewhere = status?.status === "RUNNING" && !running;
  const canRun = !!status && status.username_inputs > 0 && selected.length > 0 && !closed && !running && !busyElsewhere;
  const unsearched = status ? status.username_inputs - status.searched_inputs : 0;

  async function handleDiscover() {
    if (inFlight.current) return;
    inFlight.current = true;
    setRunning(true);
    setError(null);
    setLastRun(null);
    try {
      const run = await osintApi.discover(investigationId, selected);
      setLastRun(run);
      await onDiscovered();
    } catch (err) {
      setError(errorText(err)); // 429 included: the backend's message says when to try again; never retried here
    } finally {
      inFlight.current = false;
      setRunning(false);
    }
  }

  return (
    <View style={styles.card}>
      <View style={local.title}>
        <Radar color={colors.textMuted} size={14} />
        <Text style={local.titleText} accessibilityRole="header">
          OSINT Results
        </Text>
      </View>
      {!status ? (
        discovery.error ? (
          <>
            <ErrorBox title="Could not load OSINT results" message={discovery.error.message} />
            <Button label="Retry" variant="secondary" onPress={() => void discovery.reload()} />
          </>
        ) : (
          <LoadingState label="Loading OSINT results..." />
        )
      ) : (
        <View style={{ gap: 14 }}>
          {discovery.error && <ErrorBox title="Could not load OSINT results" message={discovery.error.message} />}
          <View style={local.stats}>
            <Stat label="Usernames searched" value={`${status.searched_inputs} / ${status.username_inputs}`} />
            <Stat label="Profiles found" value={status.profiles_found} />
            <Stat label="Not found" value={status.not_found} />
            <Stat label="Failed checks" value={status.failed} />
          </View>
          {status.last_discovered_at && <Text style={styles.muted}>Last run {formatRelative(status.last_discovered_at)}</Text>}

          {sources.length > 0 && (
            <View style={{ gap: 8 }}>
              <Text style={styles.fieldLabel}>Search on</Text>
              <View style={local.sources}>
                {sources.map((source) => {
                  const checked = source.configured && selected.includes(source.key);
                  return (
                    <Pressable
                      key={source.key}
                      accessibilityRole="checkbox"
                      accessibilityLabel={source.platform}
                      accessibilityHint={source.configured ? undefined : (source.setup_hint ?? "Not set up")}
                      accessibilityState={{ checked, disabled: !source.configured || running }}
                      disabled={!source.configured || running}
                      onPress={() => setChosen(checked ? selected.filter((key) => key !== source.key) : [...selected, source.key])}
                      style={[local.source, checked && local.sourceChecked, !source.configured && { opacity: 0.45 }]}
                    >
                      {checked && <Check color={colors.text} size={14} />}
                      <Text style={[styles.body, { fontSize: 14 }]}>{source.platform}</Text>
                      {!source.configured && <Text style={styles.muted}>(not set up)</Text>}
                    </Pressable>
                  );
                })}
              </View>
              {sources
                .filter((source) => !source.configured && source.setup_hint)
                .map((source) => (
                  <Text key={source.key} style={styles.muted}>
                    {source.platform}: {source.setup_hint}
                  </Text>
                ))}
            </View>
          )}

          <Pressable
            accessibilityRole="button"
            accessibilityLabel={running ? "Searching public sources..." : "Run OSINT Discovery"}
            accessibilityState={{ disabled: !canRun, busy: running }}
            disabled={!canRun}
            onPress={() => void handleDiscover()}
            style={({ pressed }) => [styles.button, styles.buttonPrimary, local.run, !canRun && styles.buttonDisabled, pressed && styles.buttonPressed]}
          >
            {running ? <ActivityIndicator size="small" color={colors.background} /> : <Radar color={colors.background} size={16} />}
            <Text style={[styles.buttonText, styles.buttonTextPrimary]}>{running ? "Searching public sources..." : "Run OSINT Discovery"}</Text>
          </Pressable>
          {running && (
            <Text style={styles.muted} accessibilityLiveRegion="polite">
              Checking each source one request at a time. This can take a little while.
            </Text>
          )}

          {closed && (
            <Notice tone="warning" title={`This investigation is ${investigationStatus.toLowerCase()}.`} message="Set its status to ACTIVE to run discovery." />
          )}
          {!closed && status.username_inputs === 0 && (
            <Notice title="No usernames to search" message="Add a username above, then run discovery." />
          )}
          {busyElsewhere && <Notice title="Discovery is already running for this investigation." />}
          {error && <ErrorBox title="Discovery failed" message={error} />}
          {lastRun && <RunNotice run={lastRun} />}

          {status.status === "NOT_RUN" && status.username_inputs > 0 && !running && (
            <Notice title="No OSINT results yet." message="Run discovery to search supported public sources." />
          )}
          {status.status === "FAILED" && (
            <Notice
              tone="warning"
              title="OSINT discovery could not complete because the configured sources were unavailable."
              message="No source gave a usable answer. Try again later."
            />
          )}
          {status.status === "PARTIAL" && (
            <Notice
              tone="warning"
              title="Some sources could not be checked."
              message="Results below come only from the sources that answered. A failed check says nothing about whether a profile exists."
            />
          )}
          {unsearched > 0 && status.status !== "NOT_RUN" && (
            <Notice
              title={`${plural(unsearched, "username")} added since the last run.`}
              message={`Run discovery again to include ${unsearched === 1 ? "it" : "them"}.`}
            />
          )}

          {status.checks.length > 0 && <ConnectorStatus checks={status.checks} />}
        </View>
      )}
    </View>
  );
}

function Stat({ label, value }: { label: string; value: number | string }) {
  return (
    <View style={local.stat} accessible accessibilityLabel={`${label}: ${value}`}>
      <Text style={[styles.muted, { textAlign: "center" }]}>{label}</Text>
      <Text style={local.statValue}>{value}</Text>
    </View>
  );
}

function RunNotice({ run }: { run: DiscoveryRun }) {
  const summary = `${run.found} found, ${run.not_found} not found, ${run.failed} failed across ${plural(run.connectors_run, "source")}.`;
  const profiles = `${plural(run.new_profiles, "new profile")}, ${run.updated_profiles} updated.`;
  if (run.status === "FAILED") return <Notice tone="warning" title="Discovery finished, but no source answered." message={summary} />;
  return (
    <Notice
      tone={run.status === "PARTIAL" ? "warning" : "success"}
      title={run.status === "PARTIAL" ? "Discovery finished with some failed checks." : "Discovery finished."}
      message={`${summary} ${profiles}`}
    />
  );
}

/** Every source's latest answer per username: found, failed (with the reason; not a "no account"), and not found. */
function ConnectorStatus({ checks }: { checks: CheckResult[] }) {
  const usernames = [...new Map(checks.map((check) => [check.input_id, check.username])).entries()];
  return (
    <View style={local.checks} accessibilityLabel="Source results per username">
      {usernames.map(([inputId, username]) => {
        const mine = checks.filter((check) => check.input_id === inputId);
        const found = mine.filter((check) => check.outcome === "FOUND");
        const failed = mine.filter((check) => check.outcome === "FAILED");
        const notFound = mine.filter((check) => check.outcome === "NOT_FOUND");
        return (
          <View key={inputId} style={local.check}>
            <Text style={local.mono}>@{username}</Text>
            <View style={local.sources}>
              {found.length === 0 && failed.length === 0 && <Text style={styles.muted}>No profiles found</Text>}
              {found.map((check) => (
                <Badge key={check.connector} label={`Found on ${check.platform}`} tone="success" />
              ))}
              {failed.map((check) => (
                <Badge
                  key={check.connector}
                  label={`${check.platform}: ${check.failure_reason ? FAILURE_LABELS[check.failure_reason] : "check failed"}`}
                  tone="warning"
                />
              ))}
            </View>
            {notFound.length > 0 && <Text style={styles.muted}>Not found on {notFound.map((check) => check.platform).join(", ")}</Text>}
          </View>
        );
      })}
    </View>
  );
}

const local = StyleSheet.create({
  title: { flexDirection: "row", alignItems: "center", gap: 6 },
  titleText: { color: colors.text, fontSize: 14, fontWeight: "600" },
  stats: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  stat: { flexBasis: "47%", flexGrow: 1, borderWidth: 1, borderColor: colors.border, borderRadius: 10, paddingVertical: 10, alignItems: "center", gap: 2 },
  statValue: { color: colors.text, fontSize: 22, fontWeight: "600" },
  sources: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  source: { flexDirection: "row", alignItems: "center", gap: 6, borderWidth: 1, borderColor: colors.border, borderRadius: 10, paddingHorizontal: 12, minHeight: 40 },
  sourceChecked: { borderColor: colors.textMuted, backgroundColor: colors.surfaceStrong },
  run: { flexDirection: "row", gap: 8 },
  checks: { borderWidth: 1, borderColor: colors.border, borderRadius: 10 },
  check: { padding: 12, gap: 6, borderBottomWidth: 1, borderBottomColor: colors.border },
  mono: { color: colors.text, fontFamily: fonts.mono, fontSize: 14 },
});
