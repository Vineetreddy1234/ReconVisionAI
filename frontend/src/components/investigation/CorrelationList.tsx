import type { Correlation, ReviewStatus } from "../../types/correlation";
import CorrelationCard from "./CorrelationCard";

interface CorrelationListProps {
  investigationId: number;
  items: Correlation[];
  busyId: number | null;
  reviewDisabled: boolean;
  onReview: (correlation: Correlation, status: ReviewStatus) => void;
}

export default function CorrelationList({ investigationId, items, busyId, reviewDisabled, onReview }: CorrelationListProps) {
  return (
    <div className="grid gap-3 md:grid-cols-2">
      {items.map((item) => (
        <CorrelationCard
          key={item.id}
          investigationId={investigationId}
          correlation={item}
          busy={busyId === item.id}
          reviewDisabled={reviewDisabled}
          onReview={onReview}
        />
      ))}
    </div>
  );
}
