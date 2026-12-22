/** The investigation workspace sections, in the web's tab order (frontend/src/pages/InvestigationDetailPage.tsx). */
export const WORKSPACE_SECTIONS = [
  { key: "overview", label: "Overview" },
  { key: "osint", label: "Usernames & OSINT" },
  { key: "images", label: "Images & Faces" },
  { key: "analysis", label: "Analysis" },
  { key: "timeline", label: "Timeline" },
  { key: "reports", label: "Reports" },
  { key: "audit", label: "Audit Log" },
] as const;

export type WorkspaceSection = (typeof WORKSPACE_SECTIONS)[number]["key"];

export function isWorkspaceSection(value: string | undefined): value is WorkspaceSection {
  return WORKSPACE_SECTIONS.some((section) => section.key === value);
}
