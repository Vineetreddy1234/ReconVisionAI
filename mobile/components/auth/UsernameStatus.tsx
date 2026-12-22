import { CircleCheck, CircleX } from "lucide-react-native";
import type { ReactNode } from "react";
import { ActivityIndicator, Text, View } from "react-native";

import type { UsernameCheck } from "../../hooks/useUsernameCheck";
import { colors } from "../../utils/theme";

/** The web's UsernameStatus: the line under a username field (available / taken / checking). */
export default function UsernameStatus({ status }: { status: UsernameCheck }) {
  if (status === "checking") return <Line icon={<ActivityIndicator size="small" color={colors.textFaint} />} color={colors.textFaint} text="Checking availability..." />;
  if (status === "available") return <Line icon={<CircleCheck color={colors.success} size={14} />} color={colors.success} text="Username is available" />;
  if (status === "taken") return <Line icon={<CircleX color={colors.danger} size={14} />} color={colors.danger} text="This username is already taken. Choose another one." alert />;
  return null; // idle, invalid (the field's hint explains the rules) or a failed check (saving re-checks)
}

function Line({ icon, color, text, alert }: { icon: ReactNode; color: string; text: string; alert?: boolean }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: 6, marginTop: -8 }} accessibilityRole={alert ? "alert" : "text"} accessibilityLiveRegion="polite">
      {icon}
      <Text style={{ color, fontSize: 12 }}>{text}</Text>
    </View>
  );
}
