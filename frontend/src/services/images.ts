import type { DetectedFace, ImageList, InvestigationImage } from "../types/image";
import { API_PREFIX, request, requestBlob } from "./api";

const base = (investigationId: number) => `${API_PREFIX}/investigations/${investigationId}/images`;
// Upload includes server-side validation and face detection before the response.
const UPLOAD_TIMEOUT_MS = 120_000;

export const imagesApi = {
  list: (investigationId: number) => request<ImageList>(`${base(investigationId)}?limit=100`),
  upload: (investigationId: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<InvestigationImage>(base(investigationId), { method: "POST", body: form, timeoutMs: UPLOAD_TIMEOUT_MS });
  },
  faces: (investigationId: number, imageId: number) => request<DetectedFace[]>(`${base(investigationId)}/${imageId}/faces`),
  /** The image bytes, fetched with the bearer token (storage is never publicly served). */
  file: (investigationId: number, imageId: number) => requestBlob(`${base(investigationId)}/${imageId}/file`),
  remove: (investigationId: number, imageId: number) => request<void>(`${base(investigationId)}/${imageId}`, { method: "DELETE" }),
};
