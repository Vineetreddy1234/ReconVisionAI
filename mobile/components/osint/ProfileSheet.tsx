import { ExternalLink } from "lucide-react-native";
import { useState } from "react";
import { Linking, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import type { ComparedProfile, ProfileSummary } from "../../types/osint";
import { formatDateTime } from "../../utils/format";
import { colors, fonts } from "../../utils/theme";
import { Badge, Button, ErrorBox, Sheet, styles } from "../ui";
import { ProfileMatchStatus } from "./ProfileMatchStatus";
import { isHttpsUrl, MATCH_TYPE_LABELS } from "./profiles";

/**
 * A profile's details, from the response already loaded (no extra request); with `match`, its result for one image.
 * Only the vetted https profile URL can be opened, in the device browser; the profile-supplied website stays text.
 */
export function ProfileSheet({
  profile,
  match,
  onClose,
}: {
  profile: ProfileSummary | null;
  match?: Pick<ComparedProfile, "result" | "reason" | "avatar_url"> | null;
  onClose: () => void;
}) {
  const [openError, setOpenError] = useState<string | null>(null);
  if (!profile) return null;
  const linkable = isHttpsUrl(profile.profile_url);
  const close = () => {
    setOpenError(null);
    onClose();
  };

  async function openProfile(url: string) {
    setOpenError(null);
    try {
      await Linking.openURL(url);
    } catch {
      setOpenError("Could not open the browser on this device.");
    }
  }

  return (
    <Sheet visible title={`@${profile.username}`} onClose={close}>
      <ScrollView style={{ maxHeight: 420 }} contentContainerStyle={{ gap: 10 }}>
        <View style={local.badges}>
          <Badge label={profile.platform} />
          {profile.match_type && (
            <Badge label={MATCH_TYPE_LABELS[profile.match_type]} tone={profile.match_type === "EXACT" ? "info" : "neutral"} />
          )}
        </View>
        {match ? <ProfileMatchStatus match={match} /> : null}
        <Text style={styles.muted}>
          {match
            ? "A visual comparison of this account's profile photo with an uploaded image: an investigative lead, not a confirmed identity."
            : "A public profile found by username search. It is not a confirmed identity."}
        </Text>
        {profile.display_name ? <Field label="Display name" value={profile.display_name} /> : null}
        {profile.bio ? <Field label="Bio" value={profile.bio} /> : null}
        {profile.location ? <Field label="Location" value={profile.location} /> : null}
        {profile.website_url ? <Field label="Website (from the profile; not opened)" value={profile.website_url} /> : null}
        <Field label="Profile URL" value={profile.profile_url} mono />
        <Field label={profile.match_type === "SIMILAR" ? "Similar to" : "Found for"} value={`@${profile.searched_username ?? profile.username}`} />
        {profile.source ? <Field label="Source" value={profile.source.name} /> : null}
        {profile.discovered_at ? <Field label="Discovered" value={formatDateTime(profile.discovered_at)} /> : null}
        {profile.last_seen_at ? <Field label="Last seen" value={formatDateTime(profile.last_seen_at)} /> : null}
      </ScrollView>
      {openError && <ErrorBox title="Could not open profile" message={openError} />}
      {linkable && (
        <Pressable
          accessibilityRole="link"
          accessibilityLabel="Open Profile"
          accessibilityHint="Opens the profile in your browser"
          onPress={() => void openProfile(profile.profile_url)}
          style={({ pressed }) => [styles.button, styles.buttonPrimary, local.open, pressed && styles.buttonPressed]}
        >
          <Text style={[styles.buttonText, styles.buttonTextPrimary]}>Open Profile</Text>
          <ExternalLink color={colors.background} size={16} />
        </Pressable>
      )}
      <Button label="Close" variant="secondary" onPress={close} />
    </Sheet>
  );
}

function Field({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <View style={{ gap: 2 }}>
      <Text style={styles.muted}>{label}</Text>
      <Text style={[styles.body, mono && { fontFamily: fonts.mono, fontSize: 13 }]} selectable>
        {value}
      </Text>
    </View>
  );
}

const local = StyleSheet.create({
  badges: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  open: { flexDirection: "row", gap: 8 },
});
