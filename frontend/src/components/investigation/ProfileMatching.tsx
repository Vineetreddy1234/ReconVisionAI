import { CircleCheck, CircleMinus, CircleX, ExternalLink, Globe, ImageIcon, LoaderCircle, MapPin, ScanSearch, UserRound } from "lucide-react";
import { useState } from "react";

import { osintApi } from "../../services/osint";
import type { ComparedProfile, ProfileMatchRun } from "../../types/osint";
import { cn } from "../../utils/cn";
import { errorText } from "../../utils/format";
import Badge from "../ui/Badge";
import Button from "../ui/Button";
import ErrorState from "../ui/ErrorState";
import Notice from "../ui/Notice";

const RESULT = {
  MATCH: { label: "Match found", icon: CircleCheck, className: "border-emerald-500/30 bg-emerald-600/15 text-emerald-300" },
  NO_MATCH: { label: "No match", icon: CircleX, className: "border-red-400/25 bg-red-400/10 text-red-300" },
  NOT_COMPARED: { label: "Couldn't compare (no usable profile photo)", icon: CircleMinus, className: "border-line bg-surface-strong text-zinc-400" },
} as const;

const isHttpsUrl = (value: string | null): value is string => {
  try {
    return value !== null && new URL(value).protocol === "https:";
  } catch {
    return false;
  }
};

// The last results per investigation, kept for this browser session so switching tabs (or reloading) doesn't
// lose them. They belong to one exact set of images: as soon as images are added or deleted they are
// discarded for good, so going back to an earlier set of images never brings old results back.
const storageKey = (investigationId: number) => `reconvision.profileMatches.${investigationId}`;

function loadRun(investigationId: number, imagesKey: string): ProfileMatchRun | null {
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey(investigationId)) ?? "null") as {
      imagesKey: string;
      run: ProfileMatchRun;
    } | null;
    if (saved && saved.imagesKey !== imagesKey) sessionStorage.removeItem(storageKey(investigationId));
    return saved?.imagesKey === imagesKey ? saved.run : null;
  } catch {
    return null; // storage unavailable or unreadable: just start without results
  }
}

/** Forget the saved results: called on every upload and deletion. (Image ids alone can't tell: the database
 * may give a re-uploaded image the id of the one just deleted.) */
export function clearSavedMatches(investigationId: number) {
  try {
    sessionStorage.removeItem(storageKey(investigationId));
  } catch {
    // storage unavailable: nothing was saved
  }
}

function saveRun(investigationId: number, imagesKey: string, run: ProfileMatchRun) {
  try {
    sessionStorage.setItem(storageKey(investigationId), JSON.stringify({ imagesKey, run }));
  } catch {
    // storage full or blocked: results still show until the section is left
  }
}

/** "Find matching profiles": compares every uploaded image with every discovered profile's photo and lists,
 * per image, every found account with its details and the result. `imagesKey` identifies the current set of
 * images: saved results are shown again only for the same set. */
export default function ProfileMatching({ investigationId, imagesKey }: { investigationId: number; imagesKey: string }) {
  const [run, setRun] = useState<ProfileMatchRun | null>(() => loadRun(investigationId, imagesKey));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleMatch() {
    setBusy(true);
    setError(null);
    try {
      const result = await osintApi.matchProfiles(investigationId);
      setRun(result);
      saveRun(investigationId, imagesKey, result);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const accounts = run?.images[0]?.profiles.length ?? 0;
  const matchedImages = run?.images.filter((image) => image.profiles.some((p) => p.result === "MATCH")).length ?? 0;

  return (
    <section className="space-y-4 border-t border-line pt-5" aria-label="Profile matching">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-medium text-zinc-100">Match with discovered profiles</h3>
          <p className="text-xs text-zinc-500">Compares each image with the profile photos found in Usernames &amp; OSINT.</p>
        </div>
        <Button onClick={() => void handleMatch()} disabled={busy}>
          {busy ? <LoaderCircle className="size-4 animate-spin" aria-hidden /> : <ScanSearch className="size-4" aria-hidden />}
          {busy ? "Matching..." : run ? "Match again" : "Find matching profiles"}
        </Button>
      </div>

      {error && <ErrorState title="Could not match profiles" message={error} />}

      {run && accounts === 0 && (
        <Notice tone="info" title="No accounts found yet.">
          Run OSINT discovery in Usernames &amp; OSINT first, then match again.
        </Notice>
      )}
      {run && run.profiles_not_checked > 0 && (
        <Notice tone="info" title="Some accounts were found before photo matching existed.">
          Run OSINT discovery again so they can be compared.
        </Notice>
      )}

      {run && accounts > 0 && (
        <>
          <p className={matchedImages > 0 ? "text-sm font-medium text-emerald-300" : "text-sm text-zinc-300"}>
            {matchedImages > 0
              ? `Match found for ${matchedImages} of ${run.images.length} ${run.images.length === 1 ? "image" : "images"}`
              : "No match found"}
            <span className="font-normal text-zinc-500">
              {" "}· compared with {accounts} {accounts === 1 ? "account" : "accounts"}
            </span>
          </p>
          <div className="space-y-4">
            {run.images.map((image) => {
              const matches = image.profiles.filter((p) => p.result === "MATCH").length;
              return (
                <section key={image.image_id} className="rounded-lg border border-line" aria-label={`Results for ${image.file_name}`}>
                  <header className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
                    <span className="flex min-w-0 items-center gap-2 text-sm font-medium text-zinc-100">
                      <ImageIcon className="size-4 shrink-0 text-zinc-500" aria-hidden />
                      <span className="truncate">{image.file_name}</span>
                    </span>
                    <span className={cn("text-xs", matches > 0 ? "font-medium text-emerald-300" : "text-zinc-500")}>
                      {matches > 0 ? `${matches} ${matches === 1 ? "match" : "matches"}` : "No match found"}
                    </span>
                  </header>
                  <ul className="divide-y divide-line">
                    {image.profiles.map((profile) => (
                      <AccountRow key={profile.profile_id} profile={profile} />
                    ))}
                  </ul>
                </section>
              );
            })}
          </div>
        </>
      )}
    </section>
  );
}

function AccountRow({ profile }: { profile: ComparedProfile }) {
  const result = RESULT[profile.result];
  const Icon = result.icon;
  return (
    <li className="flex flex-col gap-3 px-4 py-3 sm:flex-row sm:items-start">
      <AccountPhoto url={profile.avatar_url} />
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="font-mono text-sm text-zinc-100">@{profile.username}</span>
          <Badge>{profile.platform}</Badge>
          {profile.match_type && (
            <Badge tone={profile.match_type === "EXACT" ? "info" : "neutral"}>
              {profile.match_type === "EXACT" ? "Exact username" : "Similar username"}
            </Badge>
          )}
        </div>
        {profile.display_name && <p className="text-sm text-zinc-300">{profile.display_name}</p>}
        {profile.bio && <p className="line-clamp-2 text-xs text-zinc-400">{profile.bio}</p>}
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-zinc-500">
          {profile.searched_username && <span>Found for @{profile.searched_username}</span>}
          {profile.location && (
            <span className="flex items-center gap-1">
              <MapPin className="size-3" aria-hidden /> {profile.location}
            </span>
          )}
          {profile.website_url && (
            <span className="flex items-center gap-1 break-all">
              {/* Text, not a link: profile-supplied and unvetted. */}
              <Globe className="size-3 shrink-0" aria-hidden /> {profile.website_url}
            </span>
          )}
          {isHttpsUrl(profile.profile_url) && (
            <a
              href={profile.profile_url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1 text-zinc-300 underline-offset-4 hover:text-zinc-100 hover:underline"
            >
              Open profile <ExternalLink className="size-3" aria-hidden />
            </a>
          )}
        </div>
      </div>
      <p className={cn("flex w-fit shrink-0 items-center gap-1.5 self-start rounded-md border px-2.5 py-1 text-xs font-medium", result.className)}>
        <Icon className="size-3.5" aria-hidden />
        {result.label}
        {profile.result === "MATCH" && profile.reason && (
          <span className="font-normal opacity-80">· {profile.reason === "SAME_PICTURE" ? "same picture" : "same face"}</span>
        )}
      </p>
    </li>
  );
}

/** The profile photo that was compared, loaded straight from the platform; a placeholder if it fails. */
function AccountPhoto({ url }: { url: string | null }) {
  const [failed, setFailed] = useState(false);
  if (!isHttpsUrl(url) || failed) {
    return (
      <span className="grid size-10 shrink-0 place-items-center rounded-full border border-line bg-surface-strong text-zinc-500">
        <UserRound className="size-4" aria-hidden />
      </span>
    );
  }
  return (
    <img
      src={url}
      alt=""
      loading="lazy"
      referrerPolicy="no-referrer"
      onError={() => setFailed(true)}
      className="size-10 shrink-0 rounded-full border border-line object-cover"
    />
  );
}
