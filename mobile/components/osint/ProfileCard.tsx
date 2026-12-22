import { ExternalLink, Globe, MapPin } from "lucide-react-native";
import { memo } from "react";
import { Linking, Pressable, StyleSheet, Text, View } from "react-native";

import type { ProfileSummary } from "../../types/osint";
import { formatRelative } from "../../utils/format";
import { colors, fonts } from "../../utils/theme";
import { Badge, styles } from "../ui";
import { isHttpsUrl, MATCH_TYPE_LABELS } from "./profiles";

interface ProfileCardProps<T extends ProfileSummary> {
  profile: T;
  onOpen: (profile: T) => void;
}

/**
 * One discovered profile (the web's ProfileResultCard, same fields and order): badges + Open Profile, @username,
 * display name, bio, location, website (text only: profile-supplied), profile URL, then "Found for / Similar to".
 * A public account found by username, not a confirmed identity. Tapping the card shows the same details in a sheet.
 */
function ProfileCardView<T extends ProfileSummary>({ profile, onOpen }: ProfileCardProps<T>) {
  const matchType = profile.match_type ? MATCH_TYPE_LABELS[profile.match_type] : null;
  const linkable = isHttpsUrl(profile.profile_url);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${profile.platform} profile ${profile.username}${matchType ? `, ${matchType}` : ""}`}
      accessibilityHint="Shows the profile details"
      onPress={() => onOpen(profile)}
      style={({ pressed }) => [styles.card, { padding: 16, gap: 10 }, pressed && { opacity: 0.85 }]}
    >
      <View style={local.header}>
        <View style={{ flex: 1, gap: 6 }}>
          <View style={local.badges}>
            <Badge label={profile.platform} />
            {matchType && <Badge label={matchType} tone={profile.match_type === "EXACT" ? "info" : "neutral"} />}
          </View>
          <Text style={local.username} numberOfLines={1}>
            @{profile.username}
          </Text>
          {profile.display_name ? (
            <Text style={[styles.body, { color: colors.textSoft }]} numberOfLines={1}>
              {profile.display_name}
            </Text>
          ) : null}
        </View>
        {linkable && (
          <Pressable
            accessibilityRole="link"
            accessibilityLabel={`Open Profile @${profile.username}`}
            onPress={() => void Linking.openURL(profile.profile_url).catch(() => undefined)}
            style={local.open}
            hitSlop={6}
          >
            <Text style={local.openText}>Open Profile</Text>
            <ExternalLink color={colors.text} size={14} />
          </Pressable>
        )}
      </View>
      {profile.bio ? (
        <Text style={[styles.body, { color: colors.textMuted }]} numberOfLines={3}>
          {profile.bio}
        </Text>
      ) : null}
      <View style={{ gap: 4 }}>
        {profile.location ? (
          <View style={local.meta}>
            <MapPin color={colors.textFaint} size={14} />
            <Text style={styles.muted}>{profile.location}</Text>
          </View>
        ) : null}
        {profile.website_url ? (
          <View style={local.meta}>
            <Globe color={colors.textFaint} size={14} />
            <Text style={[styles.muted, { flex: 1 }]}>{profile.website_url}</Text>
          </View>
        ) : null}
        <Text style={[styles.muted, { fontFamily: fonts.mono }]}>{profile.profile_url}</Text>
      </View>
      <Text style={[styles.muted, local.footer]}>
        {profile.match_type === "SIMILAR" ? "Similar to" : "Found for"} @{profile.searched_username ?? profile.username}
        {profile.discovered_at ? ` · Discovered ${formatRelative(profile.discovered_at)}` : ""}
      </Text>
    </Pressable>
  );
}

export const ProfileCard = memo(ProfileCardView) as typeof ProfileCardView;

const local = StyleSheet.create({
  header: { flexDirection: "row", alignItems: "flex-start", gap: 10 },
  badges: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  username: { color: colors.text, fontSize: 14, fontFamily: fonts.mono },
  open: { flexDirection: "row", alignItems: "center", gap: 6, borderWidth: 1, borderColor: colors.border, borderRadius: 8, paddingHorizontal: 10, minHeight: 36 },
  openText: { color: colors.text, fontSize: 12, fontWeight: "500" },
  meta: { flexDirection: "row", alignItems: "center", gap: 6 },
  footer: { borderTopWidth: 1, borderTopColor: colors.border, paddingTop: 8 },
});
