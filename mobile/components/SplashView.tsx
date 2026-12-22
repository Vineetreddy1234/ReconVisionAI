import type { ReactNode } from "react";
import { ActivityIndicator, StyleSheet, Text, View } from "react-native";

import { colors } from "../utils/theme";

export default function SplashView({ children }: { children?: ReactNode }) {
  return (
    <View style={styles.container}>
      <View style={styles.mark}>
        <View style={styles.markCore} />
      </View>
      <Text style={styles.title}>ReconVision AI</Text>
      <Text style={styles.subtitle}>Automated OSINT Framework for Profile Discovery</Text>
      <View style={styles.footer}>{children ?? <ActivityIndicator color={colors.textMuted} />}</View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
    padding: 24,
    backgroundColor: colors.background,
  },
  mark: {
    width: 56,
    height: 56,
    borderRadius: 28,
    borderWidth: 3,
    borderColor: colors.text,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 14,
  },
  markCore: { width: 16, height: 16, borderRadius: 8, backgroundColor: colors.text },
  title: { color: colors.text, fontSize: 26, fontWeight: "600" },
  subtitle: { color: colors.textMuted, fontSize: 14, textAlign: "center" },
  footer: { alignSelf: "stretch", gap: 10, marginTop: 16 },
});
