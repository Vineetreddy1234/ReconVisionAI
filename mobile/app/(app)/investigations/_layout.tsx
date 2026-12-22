import { Stack } from "expo-router";

import { colors } from "../../../utils/theme";

// A deep link straight into a workspace still gets the list underneath it, so Back (and delete) land on the list.
export const unstable_settings = { initialRouteName: "index" };

/** The Investigations tab: list -> create / workspace, as a stack inside the tab. */
export default function InvestigationsLayout() {
  return (
    <Stack
      screenOptions={{
        headerStyle: { backgroundColor: colors.background },
        headerTintColor: colors.text,
        headerShadowVisible: false,
        contentStyle: { backgroundColor: colors.background },
      }}
    >
      <Stack.Screen name="index" options={{ title: "Investigations" }} />
      <Stack.Screen name="new" options={{ title: "New investigation" }} />
      <Stack.Screen name="[id]" options={{ title: "Investigation" }} />
    </Stack>
  );
}
