import type { InvestigationStatus } from "../types/investigation";
import { titleCase } from "../utils/format";
import Badge, { type BadgeTone } from "./ui/Badge";

const tones: Record<InvestigationStatus, BadgeTone> = {
  DRAFT: "neutral",
  ACTIVE: "success",
  COMPLETED: "info",
  ARCHIVED: "neutral",
};

export default function InvestigationStatusBadge({ status }: { status: InvestigationStatus }) {
  return <Badge tone={tones[status]}>{titleCase(status)}</Badge>;
}
