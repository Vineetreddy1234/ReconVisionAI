import { CircleCheck, CircleMinus, CircleX, UserRound } from "lucide-react-native";
import { useState } from "react";
import { Image, StyleSheet, Text, View } from "react-native";

import type { ComparedProfile } from "../../types/osint";
import { colors } from "../../utils/theme";
import { isHttpsUrl } from "./profiles";

// The web's wording (frontend/src/components/investigation/ProfileMatching.tsx). A visual comparison outcome,
// never an identity statement; the decision (and the threshold) is the backend's.
const RESULTS = {
  MATCH: { label: "Match found", Icon: CircleCheck, color: "#6ee7b7", border: "rgba(16,185,129,0.3)", background: "rgba(5,150,105,0.15)" },
  NO_MATCH: { label: "No match", Icon: CircleX, color: "#fca5a5", border: "rgba(248,113,113,0.25)", background: "rgba(248,113,113,0.1)" },
  NOT_COMPARED: { label: "Couldn't compare (no usable profile photo)", Icon: CircleMinus, color: colors.textMuted, border: colors.border, background: colors.surfaceStrong },
} as const;
const REASONS = { SAME_PICTURE: "same picture", FACE: "same face" } as const;

type MatchView = Pick<ComparedProfile, "result" | "reason">;
// An unknown future value reads as "couldn't compare" rather than crashing or claiming a result.
const resultOf = (match: MatchView) => RESULTS[match.result] ?? RESULTS.NOT_COMPARED;

/** The outcome in words, e.g. "Match found · same picture" (also the accessible text of a card). */
export function matchStatusText(match: MatchView): string {
  const reason = match.result === "MATCH" && match.reason ? REASONS[match.reason] : null;
  return reason ? `${resultOf(match).label} · ${reason}` : resultOf(match).label;
}

/** One profile's result for one image: the compared photo, and the outcome in words (not only colour or an icon). */
export function ProfileMatchStatus({ match }: { match: MatchView & Pick<ComparedProfile, "avatar_url"> }) {
  return (
    <View style={local.row}>
      <AccountPhoto url={match.avatar_url} />
      <MatchPill match={match} />
    </View>
  );
}

/** The outcome pill (the web's: icon, label, then a lighter "· same picture / same face"). */
export function MatchPill({ match }: { match: MatchView }) {
  const result = resultOf(match);
  const reason = match.result === "MATCH" && match.reason ? REASONS[match.reason] : null;
  return (
    <View style={[local.badge, { borderColor: result.border, backgroundColor: result.background }]} accessible accessibilityLabel={matchStatusText(match)}>
      <result.Icon color={result.color} size={14} />
      <Text style={[local.label, { color: result.color }]}>
        {result.label}
        {reason ? <Text style={local.reason}> · {reason}</Text> : null}
      </Text>
    </View>
  );
}

/** The profile photo that was compared, loaded from the platform like the web does (https only, no referrer). */
export function AccountPhoto({ url }: { url: string | null }) {
  const [failed, setFailed] = useState(false);
  if (!isHttpsUrl(url) || failed) {
    return (
      <View style={[local.photo, local.placeholder]} testID="account-photo-missing">
        <UserRound color={colors.textFaint} size={16} />
      </View>
    );
  }
  return <Image testID="account-photo" source={{ uri: url }} referrerPolicy="no-referrer" onError={() => setFailed(true)} style={local.photo} accessibilityIgnoresInvertColors accessible={false} />;
}

const local = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 10 },
  photo: { width: 40, height: 40, borderRadius: 20, borderWidth: 1, borderColor: colors.border },
  placeholder: { alignItems: "center", justifyContent: "center", backgroundColor: colors.surfaceStrong },
  badge: { alignSelf: "flex-start", flexShrink: 1, flexDirection: "row", alignItems: "center", gap: 6, borderWidth: 1, borderRadius: 6, paddingHorizontal: 10, paddingVertical: 4 },
  label: { fontSize: 12, fontWeight: "500", flexShrink: 1 },
  reason: { fontWeight: "400", opacity: 0.8 },
});
