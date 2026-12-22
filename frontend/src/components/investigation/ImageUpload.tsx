import { ImageUp, LoaderCircle } from "lucide-react";
import { type DragEvent, useRef, useState } from "react";

import { ApiError } from "../../services/api";
import { imagesApi } from "../../services/images";
import type { InvestigationImage } from "../../types/image";
import { cn } from "../../utils/cn";
import { errorText } from "../../utils/format";
import ErrorState from "../ui/ErrorState";
import Notice from "../ui/Notice";

type UploadState =
  | { kind: "idle" }
  | { kind: "uploading"; name: string }
  | { kind: "done"; image: InvestigationImage }
  | { kind: "duplicate"; message: string }
  | { kind: "error"; message: string };

interface ImageUploadProps {
  investigationId: number;
  disabledReason: string | null;
  onUploaded: (image: InvestigationImage) => Promise<unknown>;
}

/** Drag-and-drop or file picker. The backend validates the actual bytes; this only sends the file. */
export default function ImageUpload({ investigationId, disabledReason, onUploaded }: ImageUploadProps) {
  const input = useRef<HTMLInputElement>(null);
  const inFlight = useRef(false);
  const [state, setState] = useState<UploadState>({ kind: "idle" });
  const [dragging, setDragging] = useState(false);
  const uploading = state.kind === "uploading";
  const disabled = uploading || disabledReason !== null;

  async function upload(file: File | undefined) {
    if (!file || inFlight.current || disabledReason) return;
    inFlight.current = true;
    setState({ kind: "uploading", name: file.name });
    try {
      const image = await imagesApi.upload(investigationId, file);
      await onUploaded(image);
      setState({ kind: "done", image });
    } catch (err) {
      const message = errorText(err);
      setState(err instanceof ApiError && err.status === 409 ? { kind: "duplicate", message } : { kind: "error", message });
    } finally {
      inFlight.current = false;
      if (input.current) input.current.value = "";
    }
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    void upload(event.dataTransfer.files[0]);
  }

  return (
    <div className="space-y-3">
      <div
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-disabled={disabled}
        aria-label="Upload an image"
        onClick={() => !disabled && input.current?.click()}
        onKeyDown={(event) => (event.key === "Enter" || event.key === " ") && !disabled && input.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={cn(
          "flex flex-col items-center gap-2 rounded-lg border border-dashed px-4 py-8 text-center transition-colors",
          disabled ? "cursor-not-allowed border-line opacity-60" : "cursor-pointer border-zinc-600 hover:border-zinc-400 hover:bg-surface",
          dragging && "border-emerald-300 bg-emerald-400/5",
        )}
      >
        {uploading ? <LoaderCircle className="size-6 animate-spin text-zinc-300" aria-hidden /> : <ImageUp className="size-6 text-zinc-400" aria-hidden />}
        <p className="text-sm text-zinc-200">
          {uploading ? `Uploading and analyzing ${state.name}...` : "Drop an image here, or click to choose a file"}
        </p>
        <p className="text-xs text-zinc-500">JPEG, PNG or WebP. Only upload images you are authorized to analyse.</p>
        <input
          ref={input}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="hidden"
          data-testid="image-file-input"
          disabled={disabled}
          onChange={(event) => void upload(event.target.files?.[0])}
        />
      </div>

      {disabledReason && <Notice tone="warning" title={disabledReason} />}
      {state.kind === "done" && (
        <Notice tone={state.image.status === "FAILED" ? "warning" : "success"} title={`Uploaded ${state.image.file_name}`}>
          {state.image.status === "FAILED"
            ? "Image processing failed. Please try another image."
            : state.image.face_count > 0
              ? `${state.image.face_count} face${state.image.face_count === 1 ? "" : "s"} detected.`
              : "No faces detected in this image."}
        </Notice>
      )}
      {state.kind === "duplicate" && <Notice tone="warning" title="Image already uploaded">{state.message}</Notice>}
      {state.kind === "error" && <ErrorState title="Image not accepted" message={state.message} />}
    </div>
  );
}
