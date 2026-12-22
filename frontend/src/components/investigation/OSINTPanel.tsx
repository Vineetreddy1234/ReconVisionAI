import { LoaderCircle, Radar } from "lucide-react";
import { useRef, useState } from "react";

import type { ApiResource } from "../../hooks/useApiResource";
import { osintApi } from "../../services/osint";
import type { InvestigationStatus } from "../../types/investigation";
import type { DiscoveryRun, DiscoveryStatus, ProfileList } from "../../types/osint";
import { errorText } from "../../utils/format";
import Button from "../ui/Button";
import Card from "../ui/Card";
import ErrorState from "../ui/ErrorState";
import LoadingState from "../ui/LoadingState";
import Notice from "../ui/Notice";
import ConnectorStatus from "./ConnectorStatus";
import DiscoverySummary from "./DiscoverySummary";
import ProfileResultList from "./ProfileResultList";

interface OSINTPanelProps {
  investigationId: number;
  investigationStatus: InvestigationStatus;
  discovery: ApiResource<DiscoveryStatus>;
  profiles: ApiResource<ProfileList>;
  onDiscovered: (run: DiscoveryRun) => Promise<unknown>;
  /** Changes when a username is removed: the last run's notice no longer describes the usernames. */
  removals: number;
}

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? "" : "s"}`;

export default function OSINTPanel({ investigationId, investigationStatus, discovery, profiles, onDiscovered, removals }: OSINTPanelProps) {
  const [running, setRunning] = useState(false);
  const inFlight = useRef(false); // blocks a second click before the re-render disables the button
  const [lastRun, setLastRun] = useState<DiscoveryRun | null>(null);
  const [error, setError] = useState<string | null>(null);
  // The investigator's choice of sources; until they change it, every source that is set up is ticked.
  const [chosen, setChosen] = useState<string[] | null>(null);
  const [seenRemovals, setSeenRemovals] = useState(removals);
  if (seenRemovals !== removals) {
    setSeenRemovals(removals);
    setLastRun(null);
  }

  async function handleDiscover() {
    if (inFlight.current) return;
    inFlight.current = true;
    setRunning(true);
    setError(null);
    setLastRun(null);
    try {
      const run = await osintApi.discover(investigationId, selected);
      setLastRun(run);
      await onDiscovered(run);
    } catch (err) {
      setError(errorText(err));
    } finally {
      inFlight.current = false;
      setRunning(false);
    }
  }

  const status = discovery.data;
  const closed = investigationStatus === "COMPLETED" || investigationStatus === "ARCHIVED";
  const busyElsewhere = status?.status === "RUNNING" && !running;
  const sources = status?.sources ?? [];
  const selected = chosen ?? sources.filter((source) => source.configured).map((source) => source.key);
  const canRun = !!status && status.username_inputs > 0 && selected.length > 0 && !closed && !running && !busyElsewhere;
  const unsearched = status ? status.username_inputs - status.searched_inputs : 0;

  return (
    <Card title="OSINT Results" icon={<Radar className="size-3.5" aria-hidden />}>
      {discovery.error ? (
        <ErrorState title="Could not load OSINT results" message={discovery.error.message} />
      ) : !status ? (
        <LoadingState message="Loading OSINT results..." />
      ) : (
        <div className="space-y-5">
          <DiscoverySummary status={status} />

          {sources.length > 0 && (
            <fieldset className="space-y-2">
              <legend className="text-sm font-medium text-zinc-200">Search on</legend>
              <div className="flex flex-wrap gap-2">
                {sources.map((source) => {
                  const checked = source.configured && selected.includes(source.key);
                  return (
                    <label
                      key={source.key}
                      title={source.configured ? undefined : (source.setup_hint ?? "Not set up")}
                      className={
                        "flex items-center gap-2 rounded-lg border px-3 py-2 text-sm transition-colors " +
                        (!source.configured
                          ? "cursor-not-allowed border-line text-zinc-600"
                          : checked
                            ? "cursor-pointer border-zinc-500 bg-surface-strong text-zinc-100"
                            : "cursor-pointer border-line text-zinc-400 hover:text-zinc-200")
                      }
                    >
                      <input
                        type="checkbox"
                        className="size-4 accent-zinc-200"
                        checked={checked}
                        disabled={!source.configured || running}
                        onChange={(event) =>
                          setChosen(event.target.checked ? [...selected, source.key] : selected.filter((key) => key !== source.key))
                        }
                      />
                      {source.platform}
                      {!source.configured && <span className="text-xs text-zinc-600">(not set up)</span>}
                    </label>
                  );
                })}
              </div>
              {sources
                .filter((source) => !source.configured && source.setup_hint)
                .map((source) => (
                  <p key={source.key} className="text-xs text-zinc-500">
                    {source.platform}: {source.setup_hint}
                  </p>
                ))}
            </fieldset>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <Button onClick={() => void handleDiscover()} disabled={!canRun}>
              {running ? <LoaderCircle className="size-4 animate-spin" aria-hidden /> : <Radar className="size-4" aria-hidden />}
              {running ? "Searching public sources..." : "Run OSINT Discovery"}
            </Button>
            {running && <span className="text-xs text-zinc-500">Checking each source one request at a time. This can take a little while.</span>}
          </div>

          {closed && (
            <Notice tone="warning" title={`This investigation is ${investigationStatus.toLowerCase()}.`}>
              Set its status to ACTIVE to run discovery.
            </Notice>
          )}
          {!closed && status.username_inputs === 0 && (
            <Notice tone="info" title="No usernames to search">Add a username above, then run discovery.</Notice>
          )}
          {busyElsewhere && <Notice tone="info" title="Discovery is already running for this investigation." />}
          {error && <ErrorState title="Discovery failed" message={error} />}
          {lastRun && <RunNotice run={lastRun} />}

          {status.status === "NOT_RUN" && status.username_inputs > 0 && !running && (
            <Notice tone="info" title="No OSINT results yet.">
              Run discovery to search supported public sources.
            </Notice>
          )}
          {status.status === "FAILED" && (
            <Notice tone="warning" title="OSINT discovery could not complete because the configured sources were unavailable.">
              No source gave a usable answer. Try again later.
            </Notice>
          )}
          {status.status === "PARTIAL" && (
            <Notice tone="warning" title="Some sources could not be checked.">
              Results below come only from the sources that answered. A failed check says nothing about whether a
              profile exists.
            </Notice>
          )}
          {unsearched > 0 && status.status !== "NOT_RUN" && (
            <Notice tone="info" title={`${plural(unsearched, "username")} added since the last run.`}>
              Run discovery again to include {unsearched === 1 ? "it" : "them"}.
            </Notice>
          )}

          {status.checks.length > 0 && <ConnectorStatus checks={status.checks} />}

          {profiles.error ? (
            <ErrorState title="Could not load discovered profiles" message={profiles.error.message} />
          ) : profiles.data && profiles.data.items.length > 0 ? (
            <ProfileResultList profiles={profiles.data.items} total={profiles.data.total} />
          ) : (
            status.status !== "NOT_RUN" &&
            status.status !== "FAILED" && (
              <p className="text-sm text-zinc-400">No public profiles found for these usernames on the checked sources.</p>
            )
          )}
        </div>
      )}
    </Card>
  );
}

function RunNotice({ run }: { run: DiscoveryRun }) {
  const summary = `${run.found} found, ${run.not_found} not found, ${run.failed} failed across ${plural(run.connectors_run, "source")}.`;
  const profiles = `${plural(run.new_profiles, "new profile")}, ${run.updated_profiles} updated.`;
  if (run.status === "FAILED") {
    return (
      <Notice tone="warning" title="Discovery finished, but no source answered.">
        {summary}
      </Notice>
    );
  }
  return (
    <Notice tone={run.status === "PARTIAL" ? "warning" : "success"} title={run.status === "PARTIAL" ? "Discovery finished with some failed checks." : "Discovery finished."}>
      {summary} {profiles}
    </Notice>
  );
}
