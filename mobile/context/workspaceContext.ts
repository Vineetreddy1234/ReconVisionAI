import { createContext, useContext } from "react";

import type { Resource } from "../hooks/useApiResource";
import type { Investigation, InvestigationInput } from "../types/investigation";
import type { DiscoveryStatus } from "../types/osint";

/** Shared by every screen of one investigation's workspace (app/(app)/investigations/[id]/_layout.tsx). */
export interface WorkspaceContextValue {
  investigation: Investigation;
  setInvestigation: (investigation: Investigation) => void;
  inputs: Resource<InvestigationInput[]>;
  discovery: Resource<DiscoveryStatus>;
  /** Reload everything the workspace shows; call after any change (later phases: inputs, discovery, images). */
  refresh: () => Promise<void>;
  editing: boolean;
  setEditing: (editing: boolean) => void;
}

export const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function useWorkspace(): WorkspaceContextValue {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("useWorkspace must be used inside an investigation workspace");
  return value;
}
