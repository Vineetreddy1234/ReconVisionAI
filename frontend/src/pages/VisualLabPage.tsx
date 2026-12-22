import { ArrowRight, Cpu, ScanFace, Sparkles } from "lucide-react";
import { Link } from "react-router";

import InvestigationStatusBadge from "../components/InvestigationStatusBadge";
import Card from "../components/ui/Card";
import ErrorState from "../components/ui/ErrorState";
import LoadingState from "../components/ui/LoadingState";
import Notice from "../components/ui/Notice";
import PageHeader from "../components/ui/PageHeader";
import { useApiResource } from "../hooks/useApiResource";
import { investigationsApi } from "../services/investigations";
import { formatRelative } from "../utils/format";

export default function VisualLabPage() {
  const list = useApiResource(() => investigationsApi.list(), []);
  const items = list.data?.items ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Visual Match Lab"
        subtitle="Local OpenCV YuNet face detection and SFace 128-d embedding similarity across authorized investigation datasets."
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <Card title="Face Detector" icon={<ScanFace className="size-3.5" aria-hidden />}>
          <p className="text-sm font-medium text-zinc-100">OpenCV YuNet</p>
          <p className="mt-1 text-xs text-zinc-400">Runs 100% locally on uploaded JPEG, PNG, and WebP images.</p>
        </Card>
        <Card title="Face Embeddings" icon={<Cpu className="size-3.5" aria-hidden />}>
          <p className="text-sm font-medium text-zinc-100">OpenCV SFace (128-d)</p>
          <p className="mt-1 text-xs text-zinc-400">Generates local vector embeddings stored privately on disk.</p>
        </Card>
        <Card title="Similarity Search" icon={<Sparkles className="size-3.5" aria-hidden />}>
          <p className="text-sm font-medium text-zinc-100">Cosine Ranking</p>
          <p className="mt-1 text-xs text-zinc-400">Ranks faces and profile photos within each investigation.</p>
        </Card>
      </div>

      <Notice tone="info" title="Human verification required">
        Facial similarity scores are investigative leads, never identity determinations. Analysis is restricted to authorized/local datasets.
      </Notice>

      <Card title="Open Investigation Visual Workspace" icon={<ScanFace className="size-3.5" aria-hidden />}>
        {list.loading && !list.data ? (
          <LoadingState message="Loading investigations..." />
        ) : list.error ? (
          <ErrorState title="Could not load investigations" message={list.error.message} />
        ) : items.length === 0 ? (
          <p className="text-sm text-zinc-500">Create an investigation first to upload images and run face similarity.</p>
        ) : (
          <ul className="divide-y divide-line">
            {items.map((inv) => (
              <li key={inv.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-zinc-100">{inv.name}</span>
                    <InvestigationStatusBadge status={inv.status} />
                  </div>
                  <p className="text-xs text-zinc-500">Updated {formatRelative(inv.updated_at)}</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    to={`/investigations/${inv.id}?tab=images`}
                    className="inline-flex items-center gap-1 rounded-md border border-line bg-surface px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-surface-strong"
                  >
                    Images
                  </Link>
                  <Link
                    to={`/investigations/${inv.id}?tab=faces`}
                    className="inline-flex items-center gap-1 rounded-md border border-line bg-surface px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-surface-strong"
                  >
                    Face Detection
                  </Link>
                  <Link
                    to={`/investigations/${inv.id}?tab=similarity`}
                    className="inline-flex items-center gap-1 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-500/20"
                  >
                    Visual Similarity
                    <ArrowRight className="size-3" />
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
