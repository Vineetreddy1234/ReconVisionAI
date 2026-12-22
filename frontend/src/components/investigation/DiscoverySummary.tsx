import type { DiscoveryStatus } from "../../types/osint";
import { formatDateTime, formatRelative } from "../../utils/format";

export default function DiscoverySummary({ status }: { status: DiscoveryStatus }) {
  return (
    <div className="space-y-2">
      <dl className="grid grid-cols-2 gap-3 text-center sm:grid-cols-4">
        <Stat label="Usernames searched" value={`${status.searched_inputs} / ${status.username_inputs}`} />
        <Stat label="Profiles found" value={status.profiles_found} />
        <Stat label="Not found" value={status.not_found} />
        <Stat label="Failed checks" value={status.failed} />
      </dl>
      {status.last_discovered_at && (
        <p className="text-xs text-zinc-500">
          Last run{" "}
          <time dateTime={status.last_discovered_at} title={formatDateTime(status.last_discovered_at)}>
            {formatRelative(status.last_discovered_at)}
          </time>
        </p>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="rounded-lg border border-line bg-panel px-2 py-3">
      <dt className="text-xs text-zinc-500">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold tabular-nums text-zinc-50">{value}</dd>
    </div>
  );
}
