import { Plus } from "lucide-react";
import { type FormEvent, useState } from "react";

import { ApiError } from "../../services/api";
import { inputsApi } from "../../services/inputs";
import type { InvestigationInput } from "../../types/investigation";
import { errorText } from "../../utils/format";
import Button from "../ui/Button";
import ErrorState from "../ui/ErrorState";
import { TextField } from "../ui/Field";
import Notice from "../ui/Notice";

type FormState =
  | { kind: "idle" }
  | { kind: "submitting" }
  | { kind: "success"; username: string }
  | { kind: "duplicate"; message: string }
  | { kind: "invalid"; message: string }
  | { kind: "error"; message: string };

interface UsernameInputFormProps {
  investigationId: number;
  onAdded: (input: InvestigationInput) => void;
}

/** Validation is the backend's job; this form shows whatever the backend decides. */
export default function UsernameInputForm({ investigationId, onAdded }: UsernameInputFormProps) {
  const [username, setUsername] = useState("");
  const [state, setState] = useState<FormState>({ kind: "idle" });
  const submitting = state.kind === "submitting";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) return;
    setState({ kind: "submitting" });
    try {
      const added = await inputsApi.addUsername(investigationId, username);
      setUsername("");
      setState({ kind: "success", username: added.input_value });
      onAdded(added);
    } catch (err) {
      const status = err instanceof ApiError ? err.status : -1;
      const message = errorText(err);
      if (status === 409) setState({ kind: "duplicate", message });
      else if (status === 422) setState({ kind: "invalid", message });
      else setState({ kind: "error", message });
    }
  }

  return (
    <form className="space-y-3" onSubmit={handleSubmit} noValidate>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
        <div className="flex-1">
          <TextField
            label="Username"
            placeholder="e.g. john_doe_123"
            autoComplete="off"
            spellCheck={false}
            maxLength={100}
            hint="Letters, digits, '.', '_' and '-'. Stored in lower case."
            aria-invalid={state.kind === "invalid"}
            value={username}
            onChange={(event) => {
              setUsername(event.target.value);
              if (state.kind !== "submitting") setState({ kind: "idle" });
            }}
          />
        </div>
        <Button type="submit" className="sm:mb-5" disabled={submitting || !username.trim()}>
          <Plus className="size-4" aria-hidden />
          {submitting ? "Adding..." : "Add Username"}
        </Button>
      </div>

      {state.kind === "success" && <Notice tone="success" title={`Added @${state.username}`} />}
      {state.kind === "duplicate" && <Notice tone="warning" title="Username already added">{state.message}</Notice>}
      {state.kind === "invalid" && <ErrorState title="Username not accepted" message={state.message} />}
      {state.kind === "error" && <ErrorState title="Username not saved" message={state.message} />}
    </form>
  );
}
