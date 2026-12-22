import type { DetectedFace, ImageList, InvestigationImage } from "../types/image";
import { API_PREFIX, authorizedSource, request, requestBlob } from "./api";

const base = (investigationId: number) => `${API_PREFIX}/investigations/${investigationId}/images`;
// Upload includes server-side validation and face detection before the response (as on the web).
const UPLOAD_TIMEOUT_MS = 120_000;

/** A picked file: a web File/Blob (Expo web), or a native file URI that fetch streams from disk. */
export type UploadFile = { kind: "blob"; file: Blob; name: string } | { kind: "uri"; uri: string; name: string; type: string };

export const imagesApi = {
  list: (investigationId: number) => request<ImageList>(`${base(investigationId)}?limit=100`),
  /** Multipart field `file`. The backend validates the actual bytes, de-duplicates (409) and detects faces. */
  upload: (investigationId: number, file: UploadFile) => {
    const form = new FormData();
    if (file.kind === "blob") form.append("file", file.file, file.name);
    // React Native's FormData reads a { uri, name, type } part from disk; the bytes never pass through JS.
    else form.append("file", { uri: file.uri, name: file.name, type: file.type } as unknown as Blob);
    return request<InvestigationImage>(base(investigationId), { method: "POST", body: form, timeoutMs: UPLOAD_TIMEOUT_MS });
  },
  faces: (investigationId: number, imageId: number) => request<DetectedFace[]>(`${base(investigationId)}/${imageId}/faces`),
  remove: (investigationId: number, imageId: number) => request<void>(`${base(investigationId)}/${imageId}`, { method: "DELETE" }),
  /** The image bytes with the bearer token (Expo web: shown through a short-lived object URL). */
  file: (investigationId: number, imageId: number) => requestBlob(`${base(investigationId)}/${imageId}/file`),
  /** Native: the same protected file, loaded by the platform image loader with the bearer header. */
  fileSource: (investigationId: number, imageId: number) => authorizedSource(`${base(investigationId)}/${imageId}/file`),
};
