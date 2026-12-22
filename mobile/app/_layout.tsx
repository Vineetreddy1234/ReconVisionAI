import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";

import SplashView from "../components/SplashView";
import AuthProvider from "../context/AuthProvider";
import { useAuth } from "../hooks/useAuth";
import { colors } from "../utils/theme";

export default function RootLayout() {
  return (
    <AuthProvider>
      <StatusBar style="light" />
      <RootNavigator />
    </AuthProvider>
  );
}

function RootNavigator() {
  const { state } = useAuth();
  // Mount the navigators only once the stored session is resolved. A navigator that mounts later than
  // its parent loses the deep-linked route (it falls back to its first screen).
  if (state.status === "loading") return <SplashView />;
  return <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.background } }} />;
}
