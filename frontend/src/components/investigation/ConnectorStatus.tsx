import type { CheckResult, FailureReason } from "../../types/osint";

export const FAILURE_LABELS: Record<FailureReason, string> = {
  TIMEOUT: "Unavailable (timed out)",
  NETWORK_ERROR: "Unavailable (network error)",
  RATE_LIMITED: "Unavailable (rate limited)",
  ACCESS_DENIED: "Unavailable (access restricted)",
  SERVER_ERROR: "Unavailable (source error)",
  UNEXPECTED_STATUS: "Unavailable (unexpected response)",
  INVALID_RESPONSE: "Unavailable (unreadable response)",
  RESPONSE_TOO_LARGE: "Unavailable (response too large)",
  BLOCKED_DESTINATION: "Unavailable (blocked by policy)",
  UNSUPPORTED_USERNAME: "Not supported (username format)",
  INTERNAL_ERROR: "Unavailable (internal error)",
};

/** Latest answer of every source for every username: matches first, failures (with reason) next, and the
 * sources with no profile collapsed into one line. */
export default function ConnectorStatus({ checks }: { checks: CheckResult[] }) {
  const usernames = [...new Map(checks.map((check) => [check.input_id, check.username])).entries()];

  return (
    <ul className="divide-y divide-line rounded-lg border border-line" aria-label="Source results per username">
      {usernames.map(([inputId, username]) => {
        const mine = checks.filter((check) => check.input_id === inputId);
        const found = mine.filter((check) => check.outcome === "FOUND");
        const failed = mine.filter((check) => check.outcome === "FAILED");
        const notFound = mine.filter((check) => check.outcome === "NOT_FOUND");
        return (
          <li key={inputId} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-start sm:gap-4">
            <span className="shrink-0 font-mono text-sm text-zinc-200 sm:w-40 sm:truncate sm:pt-0.5">@{username}</span>
            <div className="min-w-0 flex-1 space-y-1.5">
              <div className="flex flex-wrap items-center gap-1.5">
                {found.length === 0 && failed.length === 0 && <span className="text-sm text-zinc-500">No profiles found</span>}
                {found.map((check) => (
                  <span
                    key={check.connector}
                    title={`A public profile with this username exists on ${check.platform}.`}
                    className="rounded-md border border-emerald-500/30 bg-emerald-600/15 px-2 py-0.5 text-xs font-medium text-emerald-300"
                  >
                    Found on {check.platform}
                  </span>
                ))}
                {failed.map((check) => (
                  <span
                    key={check.connector}
                    title={`${check.platform} could not be checked; this says nothing about whether a profile exists.`}
                    className="rounded-md border border-amber-400/25 bg-amber-400/10 px-2 py-0.5 text-xs text-amber-300"
                  >
                    {check.platform}: {check.failure_reason ? FAILURE_LABELS[check.failure_reason] : "check failed"}
                  </span>
                ))}
              </div>
              {notFound.length > 0 && (
                <p
                  className="text-xs text-zinc-500"
                  title="No public profile with this username was found on these sources."
                >
                  Not found on {notFound.map((check) => check.platform).join(", ")}
                </p>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
