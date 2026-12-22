import { ExternalLink } from "lucide-react";
import type { ReactNode } from "react";

import { EVIDENCE_TYPE_LABELS, type Evidence, type ReviewStatus } from "../../types/correlation";
import { formatDateTime } from "../../utils/format";
import Badge from "../ui/Badge";
import EvidenceReviewControls, { ReviewBadge } from "./EvidenceReviewControls";

const SUBJECT_LABELS: Record<Evidence["subject"]["type"], string> = {
  USERNAME_INPUT: "Investigation input",
  PROFILE: "Discovered profile",
  IMAGE: "Uploaded image",
  FACE: "Detected face",
  SIMILARITY_RESULT: "Similarity result",
};

const text = (value: unknown) => (typeof value === "string" || typeof value === "number" ? String(value) : null);

export const isHttpsUrl = (value: string | null) => {
  try {
    return value !== null && new URL(value).protocol === "https:";
  } catch {
    return false;
  }
};

/** Where the evidence came from, for each type. Values are rendered as text. */
function provenance(evidence: Evidence): Array<[string, ReactNode]> {
  const d = evidence.details;
  const rows: Array<[string, ReactNode]> = [];
  const origin =
    evidence.source?.name ??
    (evidence.evidence_type === "USERNAME" ? "Investigator input" : evidence.evidence_type === "IMAGE" ? "Investigator upload" : "Local analysis");
  rows.push(["Source", origin]);
  if (evidence.url) {
    rows.push([
      "URL",
      isHttpsUrl(evidence.url) ? (
        <a href={evidence.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 break-all text-zinc-200 underline-offset-4 hover:underline">
          {evidence.url}
          <ExternalLink className="size-3 shrink-0" aria-hidden />
        </a>
      ) : (
        evidence.url
      ),
    ]);
  }
  if (evidence.evidence_type === "IMAGE") {
    rows.push(["Image", text(d.file_name)], ["Faces", text(d.face_count)]);
    if (evidence.sha256) rows.push(["SHA-256", <span className="break-all font-mono">{evidence.sha256}</span>]);
  }
  if (evidence.evidence_type === "FACE") {
    rows.push(["Image", text(d.image_file_name)], ["Face", text(d.face_index)]);
  }
  if (evidence.evidence_type === "SIMILARITY_RESULT") {
    rows.push(
      ["Similarity", typeof d.similarity_score === "number" ? d.similarity_score.toFixed(3) : "—"],
      ["Faces", `query face ${text(d.query_face_id)} vs face ${text(d.candidate_face_id)}`],
    );
  }
  rows.push(["Related entity", `${SUBJECT_LABELS[evidence.subject.type]} #${evidence.subject.id}`]);
  rows.push(["Observed", formatDateTime(evidence.observed_at)]);
  return rows;
}

interface EvidenceCardProps {
  evidence: Evidence;
  busy: boolean;
  reviewDisabled: boolean;
  onReview: (evidence: Evidence, status: ReviewStatus) => void;
}

export default function EvidenceCard({ evidence, busy, reviewDisabled, onReview }: EvidenceCardProps) {
  return (
    <article className="flex flex-col gap-3 rounded-lg border border-line bg-panel p-4" aria-label={`Evidence: ${evidence.title}`}>
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <Badge tone="info" className="uppercase tracking-wide">{EVIDENCE_TYPE_LABELS[evidence.evidence_type]}</Badge>
          <p className="mt-2 break-words text-sm font-medium text-zinc-100">{evidence.title}</p>
        </div>
        <ReviewBadge status={evidence.status} />
      </header>
      {evidence.description && <p className="text-xs text-zinc-400">{evidence.description}</p>}
      <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 text-xs">
        {provenance(evidence).map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-zinc-500">{label}</dt>
            <dd className="min-w-0 text-zinc-300">{value ?? "—"}</dd>
          </div>
        ))}
      </dl>
      <footer className="mt-auto flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
        <span className="text-xs text-zinc-500">Created {formatDateTime(evidence.created_at)}</span>
        <EvidenceReviewControls
          noun="Evidence"
          status={evidence.status}
          busy={busy}
          disabled={reviewDisabled}
          onChange={(status) => onReview(evidence, status)}
        />
      </footer>
    </article>
  );
}
