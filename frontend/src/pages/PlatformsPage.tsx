import { CheckCircle2, Globe, KeyRound, ShieldCheck, TriangleAlert } from "lucide-react";

import Card from "../components/ui/Card";
import ErrorState from "../components/ui/ErrorState";
import LoadingState from "../components/ui/LoadingState";
import Notice from "../components/ui/Notice";
import PageHeader from "../components/ui/PageHeader";
import { useApiResource } from "../hooks/useApiResource";
import { universalSearchApi } from "../services/universalSearch";
import { cn } from "../utils/cn";

const MODE_LABELS: Record<string, { label: string; detail: string }> = {
  official_api: { label: "Official API", detail: "Direct unauthenticated or token-backed public API" },
  indexed_search: { label: "Indexed Search", detail: "Publicly indexed Google results via SerpApi (no scraping)" },
  public_http: { label: "Public HTTP", detail: "Allowlisted profile URL status check" },
};

export default function PlatformsPage() {
  const catalog = useApiResource(() => universalSearchApi.platforms(), []);
  const items = catalog.data?.items ?? [];
  const configuredCount = items.filter((i) => i.configured).length;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Platforms & Connectors"
        subtitle="Live registry of all OSINT connectors, discovery methods, and configuration status."
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-line bg-panel p-4">
          <p className="text-xs text-zinc-500">Registered Platforms</p>
          <p className="mt-1 text-2xl font-semibold text-zinc-100">{items.length}</p>
        </div>
        <div className="rounded-xl border border-line bg-panel p-4">
          <p className="text-xs text-zinc-500">Ready to Search</p>
          <p className="mt-1 text-2xl font-semibold text-emerald-300">{configuredCount}</p>
        </div>
        <div className="rounded-xl border border-line bg-panel p-4">
          <p className="text-xs text-zinc-500">Needs Setup / Unavailable</p>
          <p className="mt-1 text-2xl font-semibold text-amber-300">{items.length - configuredCount}</p>
        </div>
      </div>

      <Notice tone="info" title="Authorized OSINT Policy">
        ReconVision AI never bypasses logins, never accesses private profiles, and never performs unauthorized scraping.
        Platforms that block or restrict automated checks are reported as <strong>Unavailable</strong> or{" "}
        <strong>Not Supported</strong>.
      </Notice>

      <Card title="Connector Registry" icon={<Globe className="size-3.5" aria-hidden />}>
        {catalog.loading && !catalog.data ? (
          <LoadingState message="Loading connectors..." />
        ) : catalog.error ? (
          <ErrorState title="Could not load connector registry" message={catalog.error.message} />
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {items.map((item) => {
              const mode = MODE_LABELS[item.discovery_mode] ?? { label: item.discovery_mode, detail: "" };
              return (
                <div key={item.key} className="rounded-lg border border-line bg-surface/50 p-4 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-sm font-semibold text-zinc-100">{item.platform}</p>
                      <p className="text-xs text-zinc-500">
                        Key: <span className="font-mono">{item.key}</span> · {item.source_type.replaceAll("_", " ")}
                      </p>
                    </div>
                    <span
                      className={cn(
                        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium",
                        item.configured
                          ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                          : "border-amber-500/30 bg-amber-500/15 text-amber-300",
                      )}
                    >
                      {item.configured ? <CheckCircle2 className="size-3" /> : <TriangleAlert className="size-3" />}
                      {item.configured ? "Configured" : "Unavailable"}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-400">
                    <span className="inline-flex items-center gap-1 rounded border border-line bg-panel px-2 py-0.5">
                      <ShieldCheck className="size-3 text-zinc-400" />
                      {mode.label}
                    </span>
                    {item.enabled_in_investigations && (
                      <span className="rounded border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 text-sky-300">
                        Enabled in Investigations
                      </span>
                    )}
                  </div>
                  {mode.detail && <p className="text-xs text-zinc-500">{mode.detail}</p>}
                  {!item.configured && item.setup_hint && (
                    <p className="flex items-start gap-1.5 text-xs text-amber-300/90">
                      <KeyRound className="mt-0.5 size-3 shrink-0" />
                      {item.setup_hint}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </Card>
    </div>
  );
}
