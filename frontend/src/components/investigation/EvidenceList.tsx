import type { Evidence, ReviewStatus } from "../../types/correlation";
import EvidenceCard from "./EvidenceCard";

interface EvidenceListProps {
  items: Evidence[];
  busyId: number | null;
  reviewDisabled: boolean;
  onReview: (evidence: Evidence, status: ReviewStatus) => void;
}

export default function EvidenceList({ items, busyId, reviewDisabled, onReview }: EvidenceListProps) {
  return (
    <div className="grid gap-3 md:grid-cols-2">
      {items.map((item) => (
        <EvidenceCard key={item.id} evidence={item} busy={busyId === item.id} reviewDisabled={reviewDisabled} onReview={onReview} />
      ))}
    </div>
  );
}
