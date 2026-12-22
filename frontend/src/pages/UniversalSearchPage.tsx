import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  FolderPlus,
  Globe,
  LoaderCircle,
  MapPin,
  Radar,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  Wand2,
  XCircle,
} from "lucide-react";
import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router";

import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import ErrorState from "../components/ui/ErrorState";
import { TextField } from "../components/ui/Field";
import LoadingState from "../components/ui/LoadingState";
import Notice from "../components/ui/Notice";
import PageHeader from "../components/ui/PageHeader";
import { useApiResource } from "../hooks/useApiResource";
import { inputsApi } from "../services/inputs";
import { investigationsApi } from "../services/investigations";
import { osintApi } from "../services/osint";
import { universalSearchApi } from "../services/universalSearch";
import type { PlatformStatusKind, UniversalSearchResponse } from "../types/universalSearch";
import { cn } from "../utils/cn";
import { errorText, formatDateTime } from "../utils/format";

const MODE_LABELS: Record<string, string> = {
  official_api: "Official API",
  indexed_search: "Indexed Search",
  public_http: "Public HTTP",
};

const STATUS_STYLES: Record<PlatformStatusKind, string> = {
  FOUND: "border-emerald-500/30 bg-emerald-500/15 text-emerald-300",
  NOT_FOUND: "border-zinc-700 bg-zinc-800/60 text-zinc-400",
  UNAVAILABLE: "border-amber-500/30 bg-amber-500/15 text-amber-300",
  NOT_SUPPORTED: "border-rose-500/30 bg-rose-500/15 text-rose-300",
};

const STATUS_LABELS: Record<PlatformStatusKind, string> = {
  FOUND: "Found",
  NOT_FOUND: "Not Found",
  UNAVAILABLE: "Unavailable",
  NOT_SUPPORTED: "Not Supported",
};

interface HistoryEntry {
  username: string;
  foundCount: number;
  totalPlatforms: number;
  searchedAt: string;
}

const HISTORY_KEY = "reconvision.universalHistory";

function loadHistory(): HistoryEntry[] {
  try {
    const raw = JSON.parse(localStorage.getItem(HISTORY_KEY) ?? "[]");
    return Array.isArray(raw) ? raw.slice(0, 8) : [];
  } catch {
    return [];
  }
}

function saveHistory(entries: HistoryEntry[]) {
  try {
    localStorage.setItem(HISTORY_KEY, JSON.stringify(entries.slice(0, 8)));
  } catch {
    // ignore storage errors
  }
}

function generateVariations(raw: string): string[] {
  const base = raw.trim().replace(/^@+/, "").toLowerCase();
  if (!base || base.length < 2) return [];
  const compact = base.replace(/[._-]+/g, "");
  const parts = base.split(/[._-]+/).filter(Boolean);
  const candidates = new Set<string>();
  if (parts.length > 1) {
    candidates.add(parts.join("."));
    candidates.add(parts.join("_"));
    candidates.add(parts.join("-"));
    candidates.add(parts.join(""));
  } else if (compact.length >= 4) {
    candidates.add(`${compact}_official`);
    candidates.add(`the_${compact}`);
  }
  candidates.add(`_${compact}`);
  candidates.add(`${compact}_`);
  candidates.delete(base);
  return [...candidates].slice(0, 6);
}

function downloadBlob(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function UniversalSearchPage() {
  const navigate = useNavigate();
  const catalog = useApiResource(() => universalSearchApi.platforms(), []);
  const [username, setUsername] = useState("");
  const [selected, setSelected] = useState<string[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [result, setResult] = useState<UniversalSearchResponse | null>(null);
  const [platformFilter, setPlatformFilter] = useState<string>("ALL");
  const [matchFilter, setMatchFilter] = useState<"ALL" | "EXACT" | "SIMILAR">("ALL");
  const [savingCase, setSavingCase] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>(loadHistory);
  const [showVariations, setShowVariations] = useState(false);

  const platforms = catalog.data?.items ?? [];
  const activeKeys = selected ?? platforms.map((p) => p.key);
  const variations = generateVariations(username);

  async function executeSearch(targetUsername: string) {
    const cleaned = targetUsername.trim().replace(/^@+/, "");
    if (!cleaned) return;
    setUsername(cleaned);
    setSearching(true);
    setSearchError(null);
    setPlatformFilter("ALL");
    setMatchFilter("ALL");
    try {
      const response = await universalSearchApi.search(cleaned, activeKeys.length > 0 ? activeKeys : undefined);
      setResult(response);
      const nextHistory: HistoryEntry[] = [
        {
          username: response.username,
          foundCount: response.found_count,
          totalPlatforms: response.total_platforms,
          searchedAt: response.searched_at,
        },
        ...history.filter((h) => h.username !== response.username),
      ].slice(0, 8);
      setHistory(nextHistory);
      saveHistory(nextHistory);
    } catch (err) {
      setSearchError(errorText(err));
    } finally {
      setSearching(false);
    }
  }

  async function handleSearch(event: FormEvent) {
    event.preventDefault();
    await executeSearch(username);
  }

  function exportJson() {
    if (!result) return;
    downloadBlob(`reconvision-${result.username}.json`, JSON.stringify(result, null, 2), "application/json");
  }

  function exportCsv() {
    if (!result) return;
    const header = ["platform", "username", "match_type", "display_name", "profile_url", "bio"];
    const rows = result.profiles.map((p) =>
      [p.platform, p.username, p.match_type, p.display_name ?? "", p.profile_url, (p.bio ?? "").replaceAll("\n", " ")]
        .map((cell) => `"${String(cell).replaceAll('"', '""')}"`)
        .join(","),
    );
    downloadBlob(`reconvision-${result.username}.csv`, [header.join(","), ...rows].join("\n"), "text/csv;charset=utf-8");
  }

  async function handleSaveToInvestigation() {
    if (!result) return;
    setSavingCase(true);
    setSaveError(null);
    try {
      const created = await investigationsApi.create({
        name: `Universal Search: @${result.username}`,
        description: `Automated multi-platform discovery for @${result.username} across ${result.total_platforms} platforms.`,
      });
      await inputsApi.addUsername(created.id, result.username);
      try {
        await osintApi.discover(created.id);
      } catch {
        // Navigate to the investigation even if background discovery had a partial/source issue
      }
      navigate(`/investigations/${created.id}?tab=profiles`);
    } catch (err) {
      setSaveError(errorText(err));
      setSavingCase(false);
    }
  }

  const filteredProfiles = (result?.profiles ?? []).filter((p) => {
    if (platformFilter !== "ALL" && p.connector !== platformFilter) return false;
    if (matchFilter !== "ALL" && p.match_type !== matchFilter) return false;
    return true;
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Universal Username Search"
        subtitle="Enter one username once to check every configured public platform in parallel with compliant, source-attributed results."
      />

      <Card title="Search Across Configured Platforms" icon={<Search className="size-3.5" aria-hidden />}>
        <form onSubmit={(e) => void handleSearch(e)} className="space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1">
              <TextField
                label="Username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. vineet_reddyy"
                autoComplete="off"
                required
              />
            </div>
            <Button type="submit" disabled={searching || activeKeys.length === 0} className="sm:mb-0.5">
              {searching ? <LoaderCircle className="size-4 animate-spin" aria-hidden /> : <Search className="size-4" aria-hidden />}
              {searching ? "Scanning platforms..." : "Run Universal Search"}
            </Button>
            {variations.length > 0 && (
              <Button
                type="button"
                variant="secondary"
                onClick={() => setShowVariations((v) => !v)}
                className="sm:mb-0.5"
                title="Generate handle permutations"
              >
                <Wand2 className="size-4" aria-hidden />
                Variations
              </Button>
            )}
          </div>

          {showVariations && variations.length > 0 && (
            <div className="rv-animate-in rounded-lg border border-sky-500/25 bg-sky-500/5 p-3">
              <p className="mb-2 text-xs font-medium text-sky-300">Username Variations (click to search)</p>
              <div className="flex flex-wrap gap-1.5">
                {variations.map((variant) => (
                  <button
                    key={variant}
                    type="button"
                    onClick={() => void executeSearch(variant)}
                    className="rounded-md border border-sky-500/30 bg-panel px-2.5 py-1 font-mono text-xs text-zinc-200 transition-colors hover:border-sky-400 hover:text-sky-200"
                  >
                    @{variant}
                  </button>
                ))}
              </div>
            </div>
          )}

          {history.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-400">
              <span className="inline-flex items-center gap-1 text-zinc-500">
                <Clock className="size-3.5" />
                Recent:
              </span>
              {history.map((entry) => (
                <button
                  key={entry.username}
                  type="button"
                  onClick={() => void executeSearch(entry.username)}
                  className="inline-flex items-center gap-1.5 rounded-md border border-line bg-panel px-2 py-1 font-mono text-[11px] text-zinc-300 transition-colors hover:border-emerald-500/40 hover:text-emerald-200"
                >
                  @{entry.username}
                  <span className="text-[10px] text-emerald-400">{entry.foundCount}</span>
                </button>
              ))}
              <button
                type="button"
                onClick={() => {
                  setHistory([]);
                  saveHistory([]);
                }}
                className="ml-auto inline-flex items-center gap-1 text-[11px] text-zinc-500 hover:text-zinc-300"
              >
                <Trash2 className="size-3" />
                Clear
              </button>
            </div>
          )}

          {catalog.loading && !catalog.data ? (
            <LoadingState message="Loading supported platforms..." />
          ) : catalog.error ? (
            <ErrorState title="Could not load platforms" message={catalog.error.message} />
          ) : (
            <div className="space-y-2">
              <div className="flex items-center justify-between text-xs text-zinc-400">
                <span>Platforms ({activeKeys.length} of {platforms.length} selected)</span>
                <div className="flex gap-3">
                  <button
                    type="button"
                    className="hover:text-zinc-200"
                    onClick={() => setSelected(platforms.map((p) => p.key))}
                  >
                    Select all
                  </button>
                  <button
                    type="button"
                    className="hover:text-zinc-200"
                    onClick={() => setSelected(platforms.filter((p) => p.configured).map((p) => p.key))}
                  >
                    Configured only
                  </button>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {platforms.map((p) => {
                  const checked = activeKeys.includes(p.key);
                  return (
                    <button
                      key={p.key}
                      type="button"
                      onClick={() =>
                        setSelected(checked ? activeKeys.filter((k) => k !== p.key) : [...activeKeys, p.key])
                      }
                      title={p.configured ? `${p.platform} (${MODE_LABELS[p.discovery_mode] ?? p.discovery_mode})` : (p.setup_hint ?? "Needs configuration")}
                      className={cn(
                        "flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs transition-colors",
                        checked
                          ? "border-zinc-500 bg-surface-strong text-zinc-100"
                          : "border-line text-zinc-500 hover:text-zinc-300",
                      )}
                    >
                      <span
                        className={cn(
                          "size-1.5 rounded-full",
                          p.configured ? "bg-emerald-400" : "bg-amber-400",
                        )}
                      />
                      <span>{p.platform}</span>
                      <span className="text-[10px] text-zinc-500">
                        {MODE_LABELS[p.discovery_mode] ?? p.discovery_mode}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          <Notice tone="info" title="Compliant public discovery">
            Uses official APIs, publicly indexed search results, and public HTTP checks only. Blocked or unconfigured platforms report{" "}
            <strong>Unavailable</strong> or <strong>Not Supported</strong> rather than falsely reporting Profile Not Found.
          </Notice>
        </form>
      </Card>

      {searching && (
        <div className="rv-animate-in rv-cyber-grid flex flex-col items-center justify-center gap-4 rounded-xl border border-emerald-500/30 bg-emerald-500/5 py-12 text-center">
          <div className="relative grid size-20 place-items-center rounded-full border border-emerald-500/40 bg-panel">
            <div className="rv-radar absolute inset-0 rounded-full border-t-2 border-emerald-400" />
            <Radar className="size-8 text-emerald-300" aria-hidden />
          </div>
          <div>
            <p className="text-sm font-semibold text-zinc-100">
              Scanning {activeKeys.length} platforms for <span className="font-mono text-emerald-300">@{username.trim().replace(/^@+/, "")}</span>
            </p>
            <p className="mt-1 text-xs text-zinc-400">Querying official APIs, indexed search, and public HTTP endpoints in parallel...</p>
          </div>
        </div>
      )}

      {searchError && <ErrorState title="Universal search failed" message={searchError} />}

      {result && !searching && (
        <div className="rv-animate-in space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-panel px-5 py-4">
            <div>
              <p className="text-sm font-medium text-zinc-100">
                Combined Results for <span className="font-mono text-emerald-300">@{result.username}</span>
              </p>
              <p className="text-xs text-zinc-500">
                Searched {result.total_platforms} platforms at {formatDateTime(result.searched_at)} ·{" "}
                {result.duplicates_removed} duplicate URL{result.duplicates_removed === 1 ? "" : "s"} removed
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" onClick={exportJson} disabled={result.profiles.length === 0}>
                <Download className="size-4" aria-hidden />
                JSON
              </Button>
              <Button variant="secondary" onClick={exportCsv} disabled={result.profiles.length === 0}>
                <Download className="size-4" aria-hidden />
                CSV
              </Button>
              <Button variant="secondary" onClick={() => void handleSaveToInvestigation()} disabled={savingCase}>
                {savingCase ? <LoaderCircle className="size-4 animate-spin" aria-hidden /> : <FolderPlus className="size-4" aria-hidden />}
                Save to Investigation
              </Button>
            </div>
          </div>
          {saveError && <ErrorState title="Could not create investigation" message={saveError} />}

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <StatBox label="Platforms Checked" value={result.total_platforms} />
            <StatBox label="Found" value={result.found_count} tone="emerald" />
            <StatBox label="Not Found" value={result.not_found_count} />
            <StatBox label="Unavailable" value={result.unavailable_count} tone="amber" />
            <StatBox label="Profiles Kept" value={result.profiles.length} tone="emerald" />
          </div>

          <Card title={`Combined Public Profiles (${filteredProfiles.length})`} icon={<Sparkles className="size-3.5" aria-hidden />}>
            {result.profiles.length === 0 ? (
              <p className="text-sm text-zinc-500">No matching public profiles were returned across the checked platforms.</p>
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    aria-label="Filter by platform"
                    value={platformFilter}
                    onChange={(e) => setPlatformFilter(e.target.value)}
                    className="rounded-md border border-line bg-surface px-2.5 py-1.5 text-xs text-zinc-200"
                  >
                    <option value="ALL">All platforms ({result.profiles.length})</option>
                    {[...new Set(result.profiles.map((p) => p.connector))].map((key) => {
                      const label = result.profiles.find((p) => p.connector === key)?.platform ?? key;
                      return (
                        <option key={key} value={key}>
                          {label}
                        </option>
                      );
                    })}
                  </select>
                  <div className="flex rounded-md border border-line bg-surface p-0.5 text-xs">
                    {(["ALL", "EXACT", "SIMILAR"] as const).map((mode) => (
                      <button
                        key={mode}
                        type="button"
                        onClick={() => setMatchFilter(mode)}
                        className={cn(
                          "rounded px-2.5 py-1 transition-colors",
                          matchFilter === mode ? "bg-surface-strong text-zinc-100" : "text-zinc-400 hover:text-zinc-200",
                        )}
                      >
                        {mode === "ALL" ? "All matches" : mode === "EXACT" ? "Exact" : "Similar"}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="grid gap-3 md:grid-cols-2">
                  {filteredProfiles.map((profile) => (
                    <div
                      key={`${profile.connector}:${profile.profile_url}`}
                      className="flex gap-3.5 rounded-lg border border-line bg-surface/50 p-4"
                    >
                      {profile.avatar_url ? (
                        <img
                          src={profile.avatar_url}
                          alt=""
                          className="size-12 shrink-0 rounded-full border border-line object-cover"
                        />
                      ) : (
                        <div className="grid size-12 shrink-0 place-items-center rounded-full border border-line bg-surface-strong text-sm font-medium text-zinc-400">
                          {profile.platform.slice(0, 2).toUpperCase()}
                        </div>
                      )}
                      <div className="min-w-0 flex-1 space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="rounded border border-line bg-surface-strong px-2 py-0.5 text-[11px] font-medium text-zinc-200">
                            {profile.platform}
                          </span>
                          <span
                            className={cn(
                              "rounded border px-2 py-0.5 text-[11px] font-medium",
                              profile.match_type === "EXACT"
                                ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                                : "border-sky-500/30 bg-sky-500/15 text-sky-300",
                            )}
                          >
                            {profile.match_type === "EXACT" ? "Exact match" : "Possible match"}
                          </span>
                        </div>
                        <div>
                          <p className="truncate text-sm font-medium text-zinc-100">
                            {profile.display_name || `@${profile.username}`}
                          </p>
                          <p className="truncate font-mono text-xs text-zinc-400">@{profile.username}</p>
                        </div>
                        {profile.bio && <p className="line-clamp-2 text-xs text-zinc-400">{profile.bio}</p>}
                        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 pt-1 text-xs text-zinc-500">
                          {profile.location && (
                            <span className="inline-flex items-center gap-1">
                              <MapPin className="size-3" />
                              {profile.location}
                            </span>
                          )}
                          {profile.website_url && (
                            <a
                              href={profile.website_url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-zinc-300 hover:underline"
                            >
                              <Globe className="size-3" />
                              Website
                            </a>
                          )}
                          <a
                            href={profile.profile_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 font-medium text-emerald-300 hover:underline"
                          >
                            Open profile
                            <ExternalLink className="size-3" />
                          </a>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </Card>

          <Card title="Platform-Wise Search Status" icon={<ShieldCheck className="size-3.5" aria-hidden />}>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {result.platform_statuses.map((item) => {
                const matched = result.profiles.filter((p) => p.connector === item.connector);
                return (
                  <div key={item.connector} className="rounded-lg border border-line bg-surface/50 p-3.5">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="text-sm font-medium text-zinc-100">{item.platform}</p>
                        <p className="text-[11px] text-zinc-500">
                          {MODE_LABELS[item.discovery_mode] ?? item.discovery_mode} · {item.duration_ms} ms
                        </p>
                      </div>
                      <span className={cn("inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium", STATUS_STYLES[item.status])}>
                        {item.status === "FOUND" && <CheckCircle2 className="size-3" />}
                        {item.status === "NOT_FOUND" && <XCircle className="size-3" />}
                        {(item.status === "UNAVAILABLE" || item.status === "NOT_SUPPORTED") && <AlertTriangle className="size-3" />}
                        {STATUS_LABELS[item.status]}
                      </span>
                    </div>
                    <p className="mt-2 text-xs text-zinc-400">{item.message}</p>
                    {matched.length > 0 ? (
                      <div className="mt-2 flex flex-wrap gap-2">
                        {matched.slice(0, 2).map((p) => (
                          <a
                            key={p.profile_url}
                            href={p.profile_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-xs font-medium text-emerald-300 hover:underline"
                          >
                            Open @{p.username}
                            <ExternalLink className="size-3" />
                          </a>
                        ))}
                      </div>
                    ) : (
                      item.direct_url && (
                        <div className="mt-2">
                          <a
                            href={item.direct_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-xs text-zinc-400 hover:text-zinc-200 hover:underline"
                            title="Unverified direct URL — open in browser to check manually if private or unindexed"
                          >
                            Verify URL manually
                            <ExternalLink className="size-3" />
                          </a>
                        </div>
                      )
                    )}
                  </div>
                );
              })}
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}

function StatBox({ label, value, tone }: { label: string; value: number; tone?: "emerald" | "amber" }) {
  return (
    <div className="rounded-lg border border-line bg-panel px-4 py-3">
      <p className="text-xs text-zinc-500">{label}</p>
      <p
        className={cn(
          "mt-1 text-xl font-semibold tabular-nums",
          tone === "emerald" ? "text-emerald-300" : tone === "amber" ? "text-amber-300" : "text-zinc-100",
        )}
      >
        {value}
      </p>
    </div>
  );
}
