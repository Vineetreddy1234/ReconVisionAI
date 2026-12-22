import { ExternalLink, Globe, MapPin } from "lucide-react-native";
import { memo } from "react";
import { Linking, Pressable, StyleSheet, Text, View } from "react-native";

import type { ComparedProfile } from "../../types/osint";
import { colors, fonts } from "../../utils/theme";
import { Badge, styles } from "../ui";
import { AccountPhoto, matchStatusText, MatchPill } from "./ProfileMatchStatus";
import { isHttpsUrl, MATCH_TYPE_LABELS } from "./profiles";

interface AccountRowProps {
  profile: ComparedProfile;
  first: boolean;
  onOpen: (profile: ComparedProfile) => void;
}

/**
 * One compared account under an image (the web's AccountRow, same fields and order): photo, @username + badges,
 * display name, bio, "Found for" / location / website / Open profile, then the outcome. Tapping shows the details sheet.
 */
export const AccountRow = memo(function AccountRow({ profile, first, onOpen }: AccountRowProps) {
  const matchType = profile.match_type ? MATCH_TYPE_LABELS[profile.match_type] : null;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${profile.platform} profile ${profile.username}${matchType ? `, ${matchType}` : ""}, ${matchStatusText(profile)}`}
      accessibilityHint="Shows the profile details"
      onPress={() => onOpen(profile)}
      style={({ pressed }) => [local.row, !first && local.divider, pressed && { opacity: 0.85 }]}
    >
      <AccountPhoto url={profile.avatar_url} />
      <View style={{ gap: 4 }}>
        <View style={local.wrap}>
          <Text style={local.username}>@{profile.username}</Text>
          <Badge label={profile.platform} />
          {matchType && <Badge label={matchType} tone={profile.match_type === "EXACT" ? "info" : "neutral"} />}
        </View>
        {profile.display_name ? <Text style={[styles.body, { color: colors.textSoft }]}>{profile.display_name}</Text> : null}
        {profile.bio ? (
          <Text style={[styles.muted, { color: colors.textMuted }]} numberOfLines={2}>
            {profile.bio}
          </Text>
        ) : null}
        <View style={[local.wrap, { columnGap: 16 }]}>
          {profile.searched_username ? <Text style={styles.muted}>Found for @{profile.searched_username}</Text> : null}
          {profile.location ? (
            <View style={local.meta}>
              <MapPin color={colors.textFaint} size={12} />
              <Text style={styles.muted}>{profile.location}</Text>
            </View>
          ) : null}
          {profile.website_url ? (
            // Text, not a link: profile-supplied and unvetted.
            <View style={local.meta}>
              <Globe color={colors.textFaint} size={12} />
              <Text style={styles.muted}>{profile.website_url}</Text>
            </View>
          ) : null}
          {isHttpsUrl(profile.profile_url) && (
            <Pressable
              accessibilityRole="link"
              accessibilityLabel={`Open profile @${profile.username}`}
              onPress={() => void Linking.openURL(profile.profile_url).catch(() => undefined)}
              hitSlop={8}
              style={local.meta}
            >
              <Text style={[styles.muted, { color: colors.textSoft }]}>Open profile</Text>
              <ExternalLink color={colors.textSoft} size={12} />
            </Pressable>
          )}
        </View>
      </View>
      <MatchPill match={profile} />
    </Pressable>
  );
});

const local = StyleSheet.create({
  row: { gap: 12, paddingHorizontal: 16, paddingVertical: 12 },
  divider: { borderTopWidth: 1, borderTopColor: colors.border },
  wrap: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: 6 },
  username: { color: colors.text, fontSize: 14, fontFamily: fonts.mono },
  meta: { flexDirection: "row", alignItems: "center", gap: 4 },
});
