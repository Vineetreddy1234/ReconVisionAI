import { Image, StyleSheet, Text, View } from "react-native";

import { colors } from "../../utils/theme";

/** The ReconVision mark and name, as on the web sign-in page. */
export default function BrandHeader({ compact = false }: { compact?: boolean }) {
  return (
    <View style={styles.container} accessibilityRole="header">
      <Image
        source={require("../../assets/logo.png")}
        style={compact ? styles.logoCompact : styles.logo}
        resizeMode="contain"
        accessibilityIgnoresInvertColors
        accessible={false}
      />
      <Text style={styles.name}>ReconVision AI</Text>
      {!compact && <Text style={styles.tagline}>Automated OSINT Framework for Profile Discovery</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { alignItems: "center", gap: 6, marginTop: 8, marginBottom: 8 },
  logo: { width: 96, height: 96 }, // size-24
  logoCompact: { width: 52, height: 48, marginBottom: 2 },
  name: { color: colors.title, fontSize: 24, fontWeight: "600", letterSpacing: -0.4 }, // text-2xl semibold tracking-tight
  tagline: { color: colors.textMuted, fontSize: 14, lineHeight: 20, textAlign: "center" },
});
