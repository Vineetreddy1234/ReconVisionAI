import { AtSign, X } from "lucide-react";

import type { InputStatus, InvestigationInput } from "../../types/investigation";
import { formatDateTime, formatRelative } from "../../utils/format";
import Badge, { type BadgeTone } from "../ui/Badge";
import Button from "../ui/Button";

const statusTones: Record<InputStatus, BadgeTone> = { PENDING: "warning", READY: "success", FAILED: "danger" };
// Usernames are prepared by OSINT discovery itself, so the states read as search progress.
const statusLabels: Record<InputStatus, string> = { PENDING: "Not searched yet", READY: "Searched", FAILED: "Search failed" };

interface UsernameInputListProps {
  inputs: InvestigationInput[];
  /** Id of the input currently being removed, if any. */
  removingId: number | null;
  onRemove: (input: InvestigationInput) => void;
}

export default function UsernameInputList({ inputs, removingId, onRemove }: UsernameInputListProps) {
  if (inputs.length === 0) {
    return (
      <div className="flex flex-col items-center gap-1.5 py-8 text-center">
        <AtSign className="size-6 text-zinc-600" aria-hidden />
        <p className="text-sm text-zinc-300">No usernames added yet.</p>
        <p className="text-xs text-zinc-500">Add a username to begin building this investigation.</p>
      </div>
    );
  }

  return (
    <ul className="divide-y divide-line" aria-label="Added usernames">
      {inputs.map((item) => (
        <li key={item.id} className="flex items-center justify-between gap-3 py-3">
          <div className="min-w-0 space-y-1">
            {/* Rendered as text: React escapes it, the value is never treated as HTML. */}
            <p className="truncate font-mono text-sm text-zinc-100">@{item.input_value}</p>
            <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-500">
              <span>{item.input_type}</span>
              <span aria-hidden>•</span>
              <Badge tone={statusTones[item.status]}>{statusLabels[item.status]}</Badge>
              <span aria-hidden>•</span>
              <time dateTime={item.created_at} title={formatDateTime(item.created_at)}>
                Added {formatRelative(item.created_at)}
              </time>
            </div>
          </div>
          <Button
            variant="ghost"
            className="h-8 shrink-0 px-2.5"
            disabled={removingId !== null}
            onClick={() => onRemove(item)}
            aria-label={`Remove ${item.input_value}`}
          >
            <X className="size-4" aria-hidden />
            <span className="hidden sm:inline">{removingId === item.id ? "Removing..." : "Remove"}</span>
          </Button>
        </li>
      ))}
    </ul>
  );
}
