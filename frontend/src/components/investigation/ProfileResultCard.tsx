import { ExternalLink, Globe, MapPin } from "lucide-react";

import type { DiscoveredProfile } from "../../types/osint";
import { formatDateTime, formatRelative } from "../../utils/format";
import Badge from "../ui/Badge";

const isHttpsUrl = (value: string) => {
  try {
    return new URL(value).protocol === "https:";
  } catch {
    return false;
  }
};

/** One discovered profile. All values are rendered as text; only the vetted https profile URL is a link. */
export default function ProfileResultCard({ profile }: { profile: DiscoveredProfile }) {
  const linkable = isHttpsUrl(profile.profile_url);
  return (
    <article
      className="flex flex-col gap-3 rounded-lg border border-line bg-panel p-4"
      aria-label={`${profile.platform} profile ${profile.username}`}
    >
      <header className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge>{profile.platform}</Badge>
            {profile.match_type && (
              <Badge tone={profile.match_type === "EXACT" ? "info" : "neutral"}>
                {profile.match_type === "EXACT" ? "Exact username" : "Similar username"}
              </Badge>
            )}
          </div>
          <p className="mt-1.5 truncate font-mono text-sm text-zinc-100">@{profile.username}</p>
          {profile.display_name && <p className="truncate text-sm text-zinc-300">{profile.display_name}</p>}
        </div>
        {linkable && (
          <a
            href={profile.profile_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-line px-2.5 py-1.5 text-xs font-medium text-zinc-100 transition-colors hover:bg-surface-strong"
          >
            Open Profile
            <ExternalLink className="size-3.5" aria-hidden />
          </a>
        )}
      </header>

      {profile.bio && <p className="line-clamp-3 text-sm text-zinc-400">{profile.bio}</p>}

      <div className="space-y-1 text-xs text-zinc-500">
        {profile.location && (
          <p className="flex items-center gap-1.5">
            <MapPin className="size-3.5" aria-hidden /> {profile.location}
          </p>
        )}
        {profile.website_url && (
          <p className="flex items-center gap-1.5 break-all">
            {/* Shown as text, not a link: it is profile-supplied and unvetted. */}
            <Globe className="size-3.5 shrink-0" aria-hidden /> {profile.website_url}
          </p>
        )}
        <p className="break-all font-mono">{profile.profile_url}</p>
      </div>

      <footer className="mt-auto border-t border-line pt-2 text-xs text-zinc-500">
        {profile.match_type === "SIMILAR" ? "Similar to" : "Found for"} @{profile.searched_username ?? profile.username} ·
        Discovered{" "}
        <time dateTime={profile.discovered_at} title={formatDateTime(profile.discovered_at)}>
          {formatRelative(profile.discovered_at)}
        </time>
      </footer>
    </article>
  );
}
