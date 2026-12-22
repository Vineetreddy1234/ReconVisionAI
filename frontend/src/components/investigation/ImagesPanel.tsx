import { Images } from "lucide-react";
import { useState } from "react";

import { useApiResource } from "../../hooks/useApiResource";
import { imagesApi } from "../../services/images";
import type { InvestigationImage } from "../../types/image";
import type { InvestigationStatus } from "../../types/investigation";
import { errorText } from "../../utils/format";
import Button from "../ui/Button";
import Card from "../ui/Card";
import ConfirmDialog from "../ui/ConfirmDialog";
import ErrorState from "../ui/ErrorState";
import LoadingState from "../ui/LoadingState";
import ImageList from "./ImageList";
import ImageUpload from "./ImageUpload";
import ImageViewer from "./ImageViewer";
import ProfileMatching, { clearSavedMatches } from "./ProfileMatching";

interface ImagesPanelProps {
  investigationId: number;
  investigationStatus: InvestigationStatus;
  /** Uploads and deletions change the investigation (updated_at); let the page refresh it. */
  onChanged: () => Promise<unknown>;
  focus?: "all" | "faces" | "similarity";
}

export default function ImagesPanel({ investigationId, investigationStatus, onChanged, focus = "all" }: ImagesPanelProps) {
  const images = useApiResource(() => imagesApi.list(investigationId), [investigationId]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [toDelete, setToDelete] = useState<InvestigationImage | null>(null);
  // Bumped on every deletion: re-mounts the upload box so its "Uploaded …" message doesn't outlive the image.
  const [uploadVersion, setUploadVersion] = useState(0);

  const closed = investigationStatus === "COMPLETED" || investigationStatus === "ARCHIVED";
  const items = images.data?.items ?? [];
  const [dismissedDefault, setDismissedDefault] = useState(false);
  const selected =
    items.find((image) => image.id === selectedId) ??
    (focus === "faces" && !dismissedDefault && items.length > 0 ? items[0] : null);

  async function refresh() {
    await Promise.all([images.reload(), onChanged()]);
  }

  async function handleDelete(image: InvestigationImage) {
    setDeletingId(image.id);
    setDeleteError(null);
    try {
      await imagesApi.remove(investigationId, image.id);
      clearSavedMatches(investigationId);
      if (selectedId === image.id) setSelectedId(null);
      setToDelete(null);
      setUploadVersion((version) => version + 1);
      await refresh();
    } catch (err) {
      setDeleteError(errorText(err));
    } finally {
      setDeletingId(null);
    }
  }

  const title = focus === "faces" ? "Face Detection (YuNet)" : focus === "similarity" ? "Visual Similarity (SFace)" : "Images";
  return (
    <Card title={title} icon={<Images className="size-3.5" aria-hidden />}>
      <div className="space-y-5">
        {focus === "all" && (
          <ImageUpload
            key={uploadVersion}
            investigationId={investigationId}
            disabledReason={closed ? `This investigation is ${investigationStatus.toLowerCase()}; set it to ACTIVE to add images.` : null}
            onUploaded={() => {
              clearSavedMatches(investigationId);
              return refresh();
            }}
          />
        )}
        <ConfirmDialog
          open={toDelete !== null}
          title="Delete image?"
          confirmLabel="Delete image"
          busy={deletingId !== null}
          error={deleteError}
          onConfirm={() => toDelete && void handleDelete(toDelete)}
          onCancel={() => setToDelete(null)}
        >
          <span className="font-medium text-zinc-200">{toDelete?.file_name}</span>, its detected faces and their
          similarity results will be permanently deleted. This cannot be undone.
        </ConfirmDialog>

        {selected && (
          <ImageViewer
            investigationId={investigationId}
            image={selected}
            onClose={() => {
              setSelectedId(null);
              setDismissedDefault(true);
            }}
          />
        )}

        {images.loading && !images.data ? (
          <LoadingState message="Loading images..." />
        ) : images.error ? (
          <ErrorState
            title="Could not load images"
            message={images.error.message}
            action={
              <Button variant="secondary" onClick={() => void images.reload()}>
                Retry
              </Button>
            }
          />
        ) : (
          <ImageList
            investigationId={investigationId}
            images={images.data?.items ?? []}
            selectedId={selectedId}
            deletingId={deletingId}
            onView={(image) => {
              setDismissedDefault(false);
              setSelectedId(image.id);
            }}
            onDelete={(image) => {
              setDeleteError(null);
              setToDelete(image);
            }}
          />
        )}

        {images.data && images.data.items.length > 0 && (
          <ProfileMatching
            key={imagesKey(images.data.items)}
            investigationId={investigationId}
            imagesKey={imagesKey(images.data.items)}
          />
        )}
      </div>
    </Card>
  );
}

/** Identifies one exact set of images. The upload time is included because a re-uploaded image can get the
 * id of the one just deleted. */
function imagesKey(images: InvestigationImage[]): string {
  return images.map((image) => `${image.id}@${image.created_at}`).join(",");
}
