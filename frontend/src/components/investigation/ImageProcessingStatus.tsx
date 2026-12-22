import type { InvestigationImage } from "../../types/image";
import Badge from "../ui/Badge";

const plural = (count: number) => `${count} face${count === 1 ? "" : "s"} detected`;

/** The backend's processing state, in words. Detection means "face-like region", never identification. */
export default function ImageProcessingStatus({ image }: { image: InvestigationImage }) {
  if (image.status === "PENDING" || image.status === "PROCESSING") {
    return <Badge tone="warning">Analyzing image...</Badge>;
  }
  if (image.status === "FAILED") {
    return (
      <span className="flex flex-col gap-1">
        <Badge tone="danger">Processing failed</Badge>
        <span className="text-xs text-zinc-400">{image.processing_error ?? "Image processing failed."}</span>
      </span>
    );
  }
  return <Badge tone={image.face_count > 0 ? "success" : "neutral"}>{image.face_count > 0 ? plural(image.face_count) : "No faces detected"}</Badge>;
}
