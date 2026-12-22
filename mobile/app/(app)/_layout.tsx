import { Redirect, Tabs } from "expo-router";
import { FolderSearch, House, UserRound } from "lucide-react-native";

import { useAuth } from "../../hooks/useAuth";
import { colors } from "../../utils/theme";

/** Everything in (app) requires a signed-in user; nothing here renders before that. */
export default function AuthenticatedLayout() {
  const { state } = useAuth();

  // The root layout only mounts navigators once the session is resolved (see app/_layout.tsx). A signed-out
  // or expired session leaves the protected group immediately, so no protected screen ever flashes.
  if (state.status !== "authenticated") return <Redirect href={state.status === "anonymous" ? "/login" : "/"} />;

  return (
    <Tabs
      screenOptions={{
        headerStyle: { backgroundColor: colors.background },
        headerTintColor: colors.text,
        headerShadowVisible: false,
        sceneStyle: { backgroundColor: colors.background },
        tabBarStyle: { backgroundColor: colors.background, borderTopColor: colors.border },
        tabBarActiveTintColor: colors.text,
        tabBarInactiveTintColor: colors.textFaint,
      }}
    >
      <Tabs.Screen
        name="home"
        options={{ title: "Home", headerShown: false, tabBarIcon: ({ color, size }) => <House color={color} size={size} /> }}
      />
      <Tabs.Screen
        name="investigations"
        options={{
          title: "Investigations",
          headerShown: false, // the nested stack shows its own headers
          tabBarIcon: ({ color, size }) => <FolderSearch color={color} size={size} />,
        }}
      />
      <Tabs.Screen
        name="profile"
        options={{ title: "Profile", tabBarIcon: ({ color, size }) => <UserRound color={color} size={size} /> }}
      />
    </Tabs>
  );
}
