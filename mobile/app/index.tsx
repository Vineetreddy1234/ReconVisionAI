import { Redirect } from "expo-router";

import SplashView from "../components/SplashView";
import { Button, ErrorBox } from "../components/ui";
import { useAuth } from "../hooks/useAuth";

/** Entry route: sends the user to Home or Login; shows a retry if the backend is unreachable. */
export default function IndexScreen() {
  const { state, retry } = useAuth();

  if (state.status === "authenticated") return <Redirect href="/home" />;
  if (state.status === "anonymous") return <Redirect href="/login" />;
  if (state.status === "loading") return <SplashView />;

  return (
    <SplashView>
      <ErrorBox title="Backend unavailable" message={state.message} />
      <Button label="Retry" variant="secondary" onPress={retry} />
    </SplashView>
  );
}
