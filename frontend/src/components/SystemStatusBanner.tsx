import { RefreshCw, TriangleAlert } from "lucide-react";

import { useBackendHealth } from "../hooks/useBackendHealth";
import { api } from "../services/api";

/** Shown only when something needs fixing: backend unreachable, database down, or schema not migrated. */
export default function SystemStatusBanner() {
  const { status, health, check } = useBackendHealth();
  if (status === "checking" || status === "connected") return null;

  const problem =
    health === null
      ? { title: "Can't reach the backend", fix: `Start it (uvicorn in backend/) and check ${api.baseUrl}.` }
      : health.database !== "connected"
        ? { title: "The database is unavailable", fix: "Check DATABASE_URL in backend/.env and restart the backend." }
        : { title: "The database needs migrating", fix: "Run `alembic upgrade head` in backend/, then retry." };

  return (
    <div role="alert" className="flex items-start gap-3 rounded-lg border border-amber-400/25 bg-amber-400/10 p-3.5">
      <TriangleAlert className="mt-0.5 size-4 shrink-0 text-amber-300" aria-hidden />
      <div className="min-w-0 flex-1 text-sm">
        <p className="font-medium text-amber-200">{problem.title}</p>
        <p className="mt-0.5 text-xs text-zinc-400">{problem.fix}</p>
      </div>
      <button
        type="button"
        onClick={() => void check()}
        className="flex shrink-0 items-center gap-1.5 rounded-md px-2 py-1 text-xs text-amber-200 hover:bg-amber-400/10"
      >
        <RefreshCw className="size-3.5" aria-hidden />
        Retry
      </button>
    </div>
  );
}
