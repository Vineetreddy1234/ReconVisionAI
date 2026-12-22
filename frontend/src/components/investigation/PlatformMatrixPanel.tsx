import { AlertTriangle, CheckCircle2, Globe, XCircle } from "lucide-react";

import type { ApiResource } from "../../hooks/useApiResource";
import type { DiscoveryStatus, FailureReason } from "../../types/osint";
import { cn } from "../../utils/cn";
import Card from "../ui/Card";
import ErrorState from "../ui/ErrorState";
import LoadingState from "../ui/LoadingState";
import Notice from "../ui/Notice";
import { FAILURE_LABELS } from "./ConnectorStatus";

function statusMeta(outcome: "FOUND" | "NOT_FOUND" | "FAILED", reason: FailureReason | null) {
  if (outcome === "FOUND") {
    return { label: "Found", cls: "border-emerald-500/30 bg-emerald-500/15 text-emerald-300", icon: CheckCircle2 };
  }
  if (outcome === "NOT_FOUND") {
    return { label: "Not Found", cls: "border-zinc-700 bg-zinc-800/60 text-zinc-400", icon: XCircle };
  }
  if (reason === "UNSUPPORTED_USERNAME") {
    return { label: "Not Supported", cls: "border-rose-500/30 bg-rose-500/15 text-rose-300", icon: AlertTriangle };
  }
  return { label: "Unavailable", cls: "border-amber-500/30 bg-amber-500/15 text-amber-300", icon: AlertTriangle };
}

export default function PlatformMatrixPanel({ discovery }: { discovery: ApiResource<DiscoveryStatus> }) {
  const data = discovery.data;

  return (
    <Card title="Platform-Wise Discovery Matrix" icon={<Globe className="size-3.5" aria-hidden />}>
      {discovery.error ? (
        <ErrorState title="Could not load platform matrix" message={discovery.error.message} />
      ) : !data ? (
        <LoadingState message="Loading platform checks..." />
      ) : data.checks.length === 0 ? (
        <Notice tone="info" title="No platform checks yet">
          Run OSINT discovery from the Usernames &amp; Discovery tab to populate the platform matrix.
        </Notice>
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Metric label="Checks Run" value={data.checks.length} />
            <Metric label="Found" value={data.found} tone="emerald" />
            <Metric label="Not Found" value={data.not_found} />
            <Metric label="Unavailable / Blocked" value={data.failed} tone="amber" />
          </div>

          <div className="overflow-x-auto rounded-lg border border-line">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line bg-surface/80 text-zinc-400">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Username</th>
                  <th className="px-4 py-2.5 font-medium">Platform</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Details</th>
                  <th className="px-4 py-2.5 text-right font-medium">Duration</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.checks.map((check) => {
                  const meta = statusMeta(check.outcome, check.failure_reason);
                  const Icon = meta.icon;
                  return (
                    <tr key={`${check.input_id}:${check.connector}`} className="hover:bg-surface/40">
                      <td className="px-4 py-2.5 font-mono text-zinc-200">@{check.username}</td>
                      <td className="px-4 py-2.5 font-medium text-zinc-100">{check.platform}</td>
                      <td className="px-4 py-2.5">
                        <span className={cn("inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-medium", meta.cls)}>
                          <Icon className="size-3" />
                          {meta.label}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-zinc-400">
                        {check.outcome === "FOUND"
                          ? "Public profile observed"
                          : check.outcome === "NOT_FOUND"
                            ? "No public profile returned"
                            : check.failure_reason
                              ? FAILURE_LABELS[check.failure_reason]
                              : "Check unavailable"}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-zinc-500">{check.duration_ms} ms</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Card>
  );
}

function Metric({ label, value, tone }: { label: string; value: number; tone?: "emerald" | "amber" }) {
  return (
    <div className="rounded-lg border border-line bg-surface/50 px-3.5 py-2.5">
      <p className="text-[11px] text-zinc-500">{label}</p>
      <p
        className={cn(
          "mt-0.5 text-lg font-semibold tabular-nums",
          tone === "emerald" ? "text-emerald-300" : tone === "amber" ? "text-amber-300" : "text-zinc-100",
        )}
      >
        {value}
      </p>
    </div>
  );
}
