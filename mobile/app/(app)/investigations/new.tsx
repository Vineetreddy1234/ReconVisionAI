import { router } from "expo-router";
import { useState } from "react";

import { Button, ErrorBox, FormField, Screen } from "../../../components/ui";
import { investigationsApi } from "../../../services/investigations";
import { errorText } from "../../../utils/errors";

export default function NewInvestigationScreen() {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleCreate() {
    setSubmitting(true);
    setError(null);
    try {
      const created = await investigationsApi.create({ name: name.trim(), description: description.trim() || null });
      router.replace({ pathname: "/investigations/[id]", params: { id: String(created.id) } });
    } catch (err) {
      setError(errorText(err));
      setSubmitting(false);
    }
  }

  return (
    <Screen>
      {error && <ErrorBox title="Could not create investigation" message={error} />}
      <FormField label="Name" value={name} onChangeText={setName} maxLength={200} autoFocus />
      <FormField
        label="Description (optional)"
        value={description}
        onChangeText={setDescription}
        maxLength={5000}
        multiline
      />
      <Button label={submitting ? "Creating..." : "Create"} onPress={() => void handleCreate()} loading={submitting} disabled={!name.trim()} />
      <Button label="Cancel" variant="secondary" onPress={() => router.back()} disabled={submitting} />
    </Screen>
  );
}
