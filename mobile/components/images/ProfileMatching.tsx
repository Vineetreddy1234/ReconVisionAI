import { ImageIcon, ScanSearch } from "lucide-react-native";
import { useRef, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";

import { osintApi } from "../../services/osint";
import type { ComparedProfile, ProfileMatchRun } from "../../types/osint";
import { errorText } from "../../utils/errors";
import { colors } from "../../utils/theme";
import { AccountRow } from "../osint/AccountRow";
import { ProfileSheet } from "../osint/ProfileSheet";
import { ErrorBox, Notice, styles } from "../ui";

// The last results per investigation for this app session (memory only, never written to disk), so leaving the
// section doesn't lose them. They belong to one exact set of images: any upload or deletion discards them for good,
// so an earlier set of images never brings old results back (the web keeps them the same way, per browser session).
const saved = new Map<number, { imagesKey: string; run: ProfileMatchRun }>();

/** Forget the saved results: called on every upload and deletion. */
export function clearSavedMatches(investigationId: number) {
  saved.delete(investigationId);
}

/** Identifies one exact set of images (upload time included: a re-uploaded image can reuse a deleted one's id). */
export function imagesKey(images: { id: number; created_at: string }[]): string {
  return images.map((image) => `${image.id}@${image.created_at}`).join(",");
}

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? "" : "s"}`;

/**
 * "Match with discovered profiles" (the web's ProfileMatching): the backend compares every uploaded image with every
 * discovered profile's photo and returns, per image, every account with MATCH / NO_MATCH / NOT_COMPARED. The app
 * only asks (once per tap) and shows the answer; nothing is computed or decided here.
 */
export function ProfileMatching({ investigationId, imagesKey: key }: { investigationId: number; imagesKey: string }) {
  const [run, setRun] = useState<ProfileMatchRun | null>(() => {
    const entry = saved.get(investigationId);
    return entry?.imagesKey === key ? entry.run : null;
  });
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false); // blocks a second tap before the re-render disables the button
  const [error, setError] = useState<string | null>(null);
  const [opened, setOpened] = useState<ComparedProfile | null>(null);

  async function handleMatch() {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      const result = await osintApi.matchProfiles(investigationId);
      setRun(result);
      saved.set(investigationId, { imagesKey: key, run: result });
    } catch (err) {
      setError(errorText(err)); // the previous results stay; the user decides whether to try again
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  const accounts = run?.images[0]?.profiles.length ?? 0;
  const matchedImages = run?.images.filter((image) => image.profiles.some((profile) => profile.result === "MATCH")).length ?? 0;
  const label = busy ? "Matching..." : run ? "Match again" : "Find matching profiles";

  return (
    <View style={[styles.card, { gap: 12 }]} accessibilityLabel="Profile matching">
      <View style={{ gap: 2 }}>
        <Text style={local.title} accessibilityRole="header">
          Match with discovered profiles
        </Text>
        <Text style={styles.muted}>Compares each image with the profile photos found in Usernames &amp; OSINT.</Text>
      </View>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={label}
        accessibilityState={{ disabled: busy, busy }}
        disabled={busy}
        onPress={() => void handleMatch()}
        style={({ pressed }) => [styles.button, styles.buttonPrimary, local.run, busy && styles.buttonDisabled, pressed && styles.buttonPressed]}
      >
        {busy ? <ActivityIndicator size="small" color={colors.background} /> : <ScanSearch color={colors.background} size={16} />}
        <Text style={[styles.buttonText, styles.buttonTextPrimary]}>{label}</Text>
      </Pressable>

      {error && <ErrorBox title="Could not match profiles" message={error} />}
      {run && accounts === 0 && <Notice title="No accounts found yet." message="Run OSINT discovery in Usernames & OSINT first, then match again." />}
      {run && run.profiles_not_checked > 0 && (
        <Notice title="Some accounts were found before photo matching existed." message="Run OSINT discovery again so they can be compared." />
      )}

      {run && accounts > 0 && (
        <>
          <Text style={[styles.body, matchedImages > 0 && local.matched]} accessibilityLiveRegion="polite">
            {matchedImages > 0 ? `Match found for ${matchedImages} of ${plural(run.images.length, "image")}` : "No match found"}
            <Text style={styles.muted}> · compared with {plural(accounts, "account")}</Text>
          </Text>
          {run.images.map((image) => {
            const matches = image.profiles.filter((profile) => profile.result === "MATCH").length;
            return (
              <View key={image.image_id} style={local.image} accessibilityLabel={`Results for ${image.file_name}`}>
                <View style={local.imageHeader}>
                  <ImageIcon color={colors.textFaint} size={16} />
                  <Text style={[styles.body, { flex: 1, fontWeight: "500" }]} numberOfLines={1}>
                    {image.file_name}
                  </Text>
                  <Text style={[styles.muted, matches > 0 && local.matched]}>{matches > 0 ? `${matches} ${matches === 1 ? "match" : "matches"}` : "No match found"}</Text>
                </View>
                {/* The backend's order, as on the web: matches first, then no match, then couldn't compare. */}
                {image.profiles.map((profile, index) => (
                  <AccountRow key={profile.profile_id} profile={profile} first={index === 0} onOpen={setOpened} />
                ))}
              </View>
            );
          })}
        </>
      )}
      <ProfileSheet profile={opened} match={opened} onClose={() => setOpened(null)} />
    </View>
  );
}

const local = StyleSheet.create({
  title: { color: colors.text, fontSize: 14, fontWeight: "500" }, // the web h3: text-sm font-medium
  run: { flexDirection: "row", gap: 8 },
  matched: { color: colors.success, fontWeight: "500" },
  image: { borderWidth: 1, borderColor: colors.border, borderRadius: 12 },
  imageHeader: { flexDirection: "row", alignItems: "center", gap: 8, paddingHorizontal: 16, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: colors.border },
});
