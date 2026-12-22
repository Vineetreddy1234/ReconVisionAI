import { X } from "lucide-react";

import { useApiResource } from "../../hooks/useApiResource";
import { useImageObjectUrl } from "../../hooks/useImageObjectUrl";
import { imagesApi } from "../../services/images";
import type { InvestigationImage } from "../../types/image";
import Button from "../ui/Button";
import ErrorState from "../ui/ErrorState";
import LoadingState from "../ui/LoadingState";
import FaceOverlay from "./FaceOverlay";

interface ImageViewerProps {
  investigationId: number;
  image: InvestigationImage;
  onClose: () => void;
}

/** One image at a larger size with its stored face boxes and per-face quality. */
export default function ImageViewer({ investigationId, image, onClose }: ImageViewerProps) {
  const { url, failed } = useImageObjectUrl(investigationId, image.id);
  const faces = useApiResource(() => imagesApi.faces(investigationId, image.id), [investigationId, image.id]);

  return (
    <section aria-label={`Face results for ${image.file_name}`} className="space-y-3 rounded-lg border border-line bg-panel p-4">
      <header className="flex items-center justify-between gap-3">
        <h3 className="truncate text-sm font-medium text-zinc-100">{image.file_name}</h3>
        <Button variant="ghost" className="h-8 px-2" onClick={onClose} aria-label="Close image">
          <X className="size-4" aria-hidden />
        </Button>
      </header>

      {failed || faces.error ? (
        <ErrorState title="Could not load this image" message={faces.error?.message} />
      ) : !url || !faces.data || !image.width || !image.height ? (
        <LoadingState message="Loading image..." />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <FaceOverlay src={url} alt={image.file_name} width={image.width} height={image.height} faces={faces.data} />
          <div className="space-y-3 text-sm">
            <p className="text-zinc-300">
              {faces.data.length === 0 ? "No faces detected in this image." : `${faces.data.length} face region${faces.data.length === 1 ? "" : "s"} detected.`}
            </p>
            {faces.data.length > 0 && (
              <table className="w-full text-left text-xs" aria-label="Detected faces">
                <thead className="text-zinc-500">
                  <tr>
                    <th className="py-1 font-medium">Face</th>
                    <th className="py-1 font-medium">Box (x, y, w × h)</th>
                    <th className="py-1 font-medium">Quality</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line font-mono text-zinc-300">
                  {faces.data.map((face) => (
                    <tr key={face.id}>
                      <td className="py-1">{face.face_index}</td>
                      <td className="py-1">
                        {face.x}, {face.y}, {face.width} × {face.height}
                      </td>
                      <td className="py-1">{face.quality_score?.toFixed(2) ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <p className="text-xs text-zinc-500">
              A detected face is an image region, not an identification. Quality is a technical image-quality
              heuristic (size, sharpness, exposure), not a confidence that this is any particular person.
            </p>
          </div>
        </div>
      )}
    </section>
  );
}
