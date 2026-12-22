import { Text } from "react-native";

import { styles } from "../ui";

/** The web's ResendLink: "Resend code", replaced by a countdown until the server allows another code. */
export default function ResendLink({ seconds, disabled, onResend }: { seconds: number; disabled: boolean; onResend: () => void }) {
  return (
    <Text style={[styles.muted, { textAlign: "center" }]}>
      Didn&apos;t get it?{" "}
      {seconds > 0 ? (
        `Resend in ${seconds}s`
      ) : (
        <Text
          style={{ color: "#e4e4e7", fontWeight: "500", opacity: disabled ? 0.5 : 1 }}
          accessibilityRole="button"
          accessibilityState={{ disabled }}
          onPress={disabled ? undefined : onResend}
        >
          Resend code
        </Text>
      )}
    </Text>
  );
}
