import type { InvestigationInput } from "../types/investigation";
import { API_PREFIX, request } from "./api";

const inputsUrl = (investigationId: number) => `${API_PREFIX}/investigations/${investigationId}/inputs`;

export const inputsApi = {
  list: (investigationId: number) => request<InvestigationInput[]>(inputsUrl(investigationId)),
  /** The backend validates, normalizes (lower-case) and de-duplicates (409); it returns the stored input. */
  addUsername: (investigationId: number, username: string) =>
    request<InvestigationInput>(inputsUrl(investigationId), {
      method: "POST",
      body: { input_type: "USERNAME", input_value: username },
    }),
  remove: (investigationId: number, inputId: number) => request<void>(`${inputsUrl(investigationId)}/${inputId}`, { method: "DELETE" }),
};
