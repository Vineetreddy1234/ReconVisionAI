import { Redirect, router, useLocalSearchParams } from "expo-router";
import { Text } from "react-native";

import { Button, ErrorBox, Notice, Screen, styles } from "../../../../components/ui";
import { WORKSPACE_SECTIONS, isWorkspaceSection } from "../../../../constants/workspace";
import { useWorkspace } from "../../../../context/workspaceContext";

/**
 * Workspace sections that later mobile phases fill in (Audit Log remains). Each phase adds its own route
 * file (as osint.tsx, images.tsx, analysis.tsx, timeline.tsx and reports.tsx did), which takes precedence over this one.
 */
export default function WorkspaceSectionScreen() {
  const { section } = useLocalSearchParams<{ section: string }>();
  const { investigation } = useWorkspace();

  if (section === "overview") return <Redirect href={{ pathname: "/investigations/[id]", params: { id: String(investigation.id) } }} />;
  if (!isWorkspaceSection(section)) {
    return (
      <Screen>
        <ErrorBox title="Section not found" message="This investigation has no such section." />
        <Button
          label="Go to Overview"
          variant="secondary"
          onPress={() => router.replace({ pathname: "/investigations/[id]", params: { id: String(investigation.id) } })}
        />
      </Screen>
    );
  }

  const label = WORKSPACE_SECTIONS.find((item) => item.key === section)?.label ?? "";
  return (
    <Screen>
      <Text style={styles.heading} accessibilityRole="header">
        {label.toUpperCase()}
      </Text>
      <Notice title="Not available on mobile yet" message={`Open this investigation in the ReconVision web app to use ${label}.`} />
    </Screen>
  );
}
