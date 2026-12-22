import { Images } from "lucide-react";

import type { InvestigationImage } from "../../types/image";
import ImageCard from "./ImageCard";

interface ImageListProps {
  investigationId: number;
  images: InvestigationImage[];
  selectedId: number | null;
  deletingId: number | null;
  onView: (image: InvestigationImage) => void;
  onDelete: (image: InvestigationImage) => void;
}

export default function ImageList({ investigationId, images, selectedId, deletingId, onView, onDelete }: ImageListProps) {
  if (images.length === 0) {
    return (
      <div className="flex flex-col items-center gap-1.5 py-8 text-center">
        <Images className="size-6 text-zinc-600" aria-hidden />
        <p className="text-sm text-zinc-300">No images uploaded yet.</p>
        <p className="text-xs text-zinc-500">Upload an authorized image to begin visual analysis.</p>
      </div>
    );
  }
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" role="list" aria-label="Uploaded images">
      {images.map((image) => (
        <div role="listitem" key={image.id}>
          <ImageCard
            investigationId={investigationId}
            image={image}
            selected={selectedId === image.id}
            deleting={deletingId === image.id}
            onView={() => onView(image)}
            onDelete={() => onDelete(image)}
          />
        </div>
      ))}
    </div>
  );
}
