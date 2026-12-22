import type { DiscoveredProfile } from "../../types/osint";
import ProfileResultCard from "./ProfileResultCard";

// The exact username first, then similar ones (keeping the server's order within each group).
const rank = (profile: DiscoveredProfile) => (profile.match_type === "EXACT" ? 0 : 1);

export default function ProfileResultList({ profiles, total }: { profiles: DiscoveredProfile[]; total: number }) {
  const ordered = [...profiles].sort((a, b) => rank(a) - rank(b));
  return (
    <section className="space-y-3" aria-label="Discovered profiles">
      <div className="grid gap-3 md:grid-cols-2">
        {ordered.map((profile) => (
          <ProfileResultCard key={profile.id} profile={profile} />
        ))}
      </div>
      {total > profiles.length && (
        <p className="text-xs text-zinc-500">
          Showing {profiles.length} of {total} profiles.
        </p>
      )}
    </section>
  );
}
