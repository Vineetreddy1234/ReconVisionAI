import type { ReactNode } from "react";
import { Text, View } from "react-native";

import { colors } from "../../utils/theme";
import { Screen, styles } from "../ui";
import BrandHeader from "./BrandHeader";

/** The web's AuthLayout: brand, then a card with a centred title + subtitle and the form, then a footer line. */
export default function AuthLayout({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer: ReactNode }) {
  return (
    <Screen edges={["top", "bottom"]} centered>
      <BrandHeader />
      <View style={[styles.card, { gap: 16 }]}>
        <View style={{ alignItems: "center", gap: 2 }}>
          <Text style={{ color: colors.text, fontSize: 16, fontWeight: "600" }} accessibilityRole="header">
            {title}
          </Text>
          <Text style={styles.muted}>{subtitle}</Text>
        </View>
        {children}
      </View>
      <Text style={[styles.body, { color: colors.textMuted, textAlign: "center" }]}>{footer}</Text>
    </Screen>
  );
}
