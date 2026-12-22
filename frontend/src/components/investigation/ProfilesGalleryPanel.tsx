import { Users } from "lucide-react";
import { useState } from "react";

import type { ApiResource } from "../../hooks/useApiResource";
import type { ProfileList } from "../../types/osint";
import { cn } from "../../utils/cn";
import Card from "../ui/Card";
import ErrorState from "../ui/ErrorState";
import LoadingState from "../ui/LoadingState";
import Notice from "../ui/Notice";
import ProfileResultList from "./ProfileResultList";

export default function ProfilesGalleryPanel({ profiles }: { profiles: ApiResource<ProfileList> }) {
  const [platform, setPlatform] = useState("ALL");
  const [matchType, setMatchType] = useState<"ALL" | "EXACT" | "SIMILAR">("ALL");
  const [query, setQuery] = useState("");

  const items = profiles.data?.items ?? [];
  const platforms = [...new Set(items.map((p) => p.platform))];
  const q = query.trim().toLowerCase();
  const filtered = items.filter((p) => {
    if (platform !== "ALL" && p.platform !== platform) return false;
    if (matchType !== "ALL" && p.match_type !== matchType) return false;
    if (q) {
      const hay = `${p.username} ${p.display_name ?? ""} ${p.bio ?? ""} ${p.platform}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  return (
    <Card title={`Discovered Public Profiles (${items.length})`} icon={<Users className="size-3.5" aria-hidden />}>
      {profiles.error ? (
        <ErrorState title="Could not load profiles" message={profiles.error.message} />
      ) : !profiles.data ? (
        <LoadingState message="Loading discovered profiles..." />
      ) : items.length === 0 ? (
        <Notice tone="info" title="No profiles discovered yet">
          Run OSINT discovery to collect matching public profiles across configured platforms.
        </Notice>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter by username, name, or bio..."
              className="min-w-52 flex-1 rounded-md border border-line bg-surface px-3 py-1.5 text-xs text-zinc-200 placeholder:text-zinc-500"
            />
            <select
              aria-label="Filter by platform"
              value={platform}
              onChange={(e) => setPlatform(e.target.value)}
              className="rounded-md border border-line bg-surface px-2.5 py-1.5 text-xs text-zinc-200"
            >
              <option value="ALL">All platforms ({items.length})</option>
              {platforms.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
            <div className="flex rounded-md border border-line bg-surface p-0.5 text-xs">
              {(["ALL", "EXACT", "SIMILAR"] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setMatchType(mode)}
                  className={cn(
                    "rounded px-2.5 py-1 transition-colors",
                    matchType === mode ? "bg-surface-strong text-zinc-100" : "text-zinc-400 hover:text-zinc-200",
                  )}
                >
                  {mode === "ALL" ? "All" : mode === "EXACT" ? "Exact" : "Similar"}
                </button>
              ))}
            </div>
          </div>
          <ProfileResultList profiles={filtered} total={filtered.length} />
        </div>
      )}
    </Card>
  );
}
