import { Eye, ImageOff, Trash2 } from "lucide-react";

import { useImageObjectUrl } from "../../hooks/useImageObjectUrl";
import type { InvestigationImage } from "../../types/image";
import { cn } from "../../utils/cn";
import { formatBytes, formatDateTime, formatRelative } from "../../utils/format";
import Button from "../ui/Button";
import ImageProcessingStatus from "./ImageProcessingStatus";

interface ImageCardProps {
  investigationId: number;
  image: InvestigationImage;
  selected: boolean;
  deleting: boolean;
  onView: () => void;
  onDelete: () => void;
}

export default function ImageCard({ investigationId, image, selected, deleting, onView, onDelete }: ImageCardProps) {
  const { url, failed } = useImageObjectUrl(investigationId, image.id);
  return (
    <article
      aria-label={`Image ${image.file_name}`}
      className={cn("flex flex-col overflow-hidden rounded-lg border bg-panel", selected ? "border-emerald-300/60" : "border-line")}
    >
      <div className="flex aspect-[4/3] items-center justify-center bg-zinc-950">
        {url ? (
          <img src={url} alt={image.file_name} className="h-full w-full object-contain" />
        ) : failed ? (
          <ImageOff className="size-6 text-zinc-600" aria-label="Preview unavailable" />
        ) : (
          <span className="text-xs text-zinc-600">Loading preview...</span>
        )}
      </div>
      <div className="flex flex-1 flex-col gap-2 p-3">
        <p className="truncate text-sm font-medium text-zinc-100" title={image.file_name}>
          {image.file_name}
        </p>
        <p className="text-xs text-zinc-500">
          {image.width && image.height ? `${image.width} × ${image.height}` : "—"} · {formatBytes(image.file_size)} ·{" "}
          {image.mime_type.replace("image/", "").toUpperCase()}
        </p>
        <ImageProcessingStatus image={image} />
        <p className="text-xs text-zinc-500">
          Uploaded <time dateTime={image.created_at} title={formatDateTime(image.created_at)}>{formatRelative(image.created_at)}</time>
        </p>
        <div className="mt-auto flex gap-2 pt-1">
          <Button variant="secondary" className="h-8 flex-1 px-2 text-xs" onClick={onView} disabled={image.status !== "READY"}>
            <Eye className="size-3.5" aria-hidden />
            {selected ? "Viewing" : "View faces"}
          </Button>
          <Button
            variant="ghost"
            className="h-8 px-2 text-xs text-red-300"
            onClick={onDelete}
            disabled={deleting}
            aria-label={`Delete ${image.file_name}`}
          >
            <Trash2 className="size-3.5" aria-hidden />
            {deleting ? "Deleting..." : "Delete"}
          </Button>
        </div>
      </div>
    </article>
  );
}
